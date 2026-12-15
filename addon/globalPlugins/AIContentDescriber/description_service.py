# Vision API interfaces for the AI Content Describer NVDA add-on
# Copyright (C) 2023 - 2026, Carter Temm
# This add-on is free software, licensed under the terms of the GNU General Public License (version 2).
# For more details see: https://www.gnu.org/licenses/gpl-2.0.html


import base64
import json
import functools
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import hashlib
import threading
import uuid
import vivo_auth
import logHandler

log = logHandler.log

import addonHandler

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	log.warning(
		"Couldn't initialise translations. Is this addon running from NVDA's scratchpad directory?"
	)

import config_handler as ch
import cache
import claude_cli
from computer_use import ACTION_OK, SYSTEM_PROMPT, format_focus_context

OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
# OpenRouter sends this message when the useful text is in metadata.raw.
GENERIC_PROVIDER_ERROR = "Provider returned error"
# Claude Code model aliases and their display names, in the order shown in the settings.
CLAUDE_CLI_MODELS = {"haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus"}
CLAUDE_CLI_EFFORT_MODELS = ("sonnet", "opus")
# Haiku is not offered for computer control. In testing, it sent clicks before it looked at the screen.
CLAUDE_CLI_COMPUTER_USE_MODELS = ("sonnet", "opus")
CLAUDE_CLI_SYSTEM_PROMPT = "You describe images and answer questions about them for a blind or low-vision user."
# The model reads these labels, they must stay in English.
CLAUDE_CLI_EARLIER_USER_LABEL = "Earlier user message:"
CLAUDE_CLI_EARLIER_ASSISTANT_LABEL = "Earlier assistant reply:"
CLAUDE_CLI_CURRENT_LABEL = "Current user message. Answer this one:"
# Claude Code bills these outside the Claude plan.
CLAUDE_CLI_BILLING_VARIABLES = (
	"ANTHROPIC_API_KEY",
	"ANTHROPIC_AUTH_TOKEN",
	"CLAUDE_CODE_USE_BEDROCK",
	"CLAUDE_CODE_USE_VERTEX",
	"CLAUDE_CODE_USE_FOUNDRY",
	"CLAUDE_CODE_USE_ANTHROPIC_AWS",
	"CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD",
	"CLAUDE_CODE_USE_MANTLE",
)


class ReportedError(IOError):
	"""A request error that post() has already spoken."""


class StepResult:
	"""Represents a single call to a model following a computer-use request."""

	def __init__(self, text, actions, is_complete, pending):
		self.text = text
		self.actions = actions
		self.is_complete = is_complete
		self.pending = pending


def encode_image(image_path):
	with open(image_path, "rb") as image_file:
		return base64.b64encode(image_file.read()).decode("utf-8")


def detect_image_media_type(base64_data):
	"""Detect the media type of an image from its base64-encoded data.

	Examines magic bytes to determine the actual image format rather than
	relying on file extensions, which may not match the image content
	(e.g. clipboard images).
	"""
	header = base64.b64decode(base64_data[:32])
	if header[:3] == b"\xff\xd8\xff":
		return "image/jpeg"
	if header[:8] == b"\x89PNG\r\n\x1a\n":
		return "image/png"
	if header[:4] == b"GIF8":
		return "image/gif"
	if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
		return "image/webp"
	return "image/png"


def get_image_hash(image_path):
	"""Generate a consistent hash for an image file to use as conversation key"""
	with open(image_path, "rb") as f:
		return hashlib.md5(f.read()).hexdigest()


def get(*args, **kwargs):
	"""Get the contents of a URL and report status information back to NVDA.
	Arguments are the same as those accepted by urllib.request.urlopen.
	"""
	import ui
	import tones

	# translators: error
	error = _("error")
	try:
		response = urllib.request.urlopen(*args, **kwargs).read()
	except IOError as i:
		tones.beep(150, 200)
		# translators: message spoken when we can't connect (error with connection)
		error_connection = _("error making connection")
		if str(i).find("Errno 11001") > -1:
			ui.message(error_connection)
		elif str(i).find("Errno 10060") > -1:
			ui.message(error_connection)
		elif str(i).find("Errno 10061") > -1:
			# translators: message spoken when the connection is refused by our target
			ui.message(_("error, connection refused by target"))
		else:
			reason = str(i)
			if hasattr(i, "fp"):
				error_text = i.fp.read()
				error_text = json.loads(error_text)
				if "error" in error_text:
					err = error_text["error"]
					if isinstance(err, dict) and "message" in err:
						reason += ". " + err["message"]
					elif isinstance(err, str):
						reason += ". " + err
			ui.message(error + ": " + reason)
			raise
		return
	except Exception as i:
		tones.beep(150, 200)
		ui.message(error + ": " + str(i))
		return
	return response


def _get_api_error_text(err):
	"""Return the most useful text from an API error object."""
	message = err.get("message")
	if message != GENERIC_PROVIDER_ERROR:
		return message
	raw = (err.get("metadata") or {}).get("raw")
	if not raw or not isinstance(raw, str):
		return message
	try:
		provider_error = json.loads(raw)
		return (provider_error.get("error") or provider_error).get("message") or raw
	except (ValueError, AttributeError):
		return raw


def _describe_request_error(error, error_hints=None):
	"""Return the hint for the HTTP status if there is one. Otherwise, return the error details.
	If the hint contains {error}, it is replaced with the error details."""
	detail = _get_request_error_detail(error)
	hint = (error_hints or {}).get(getattr(error, "code", None))
	return hint.format(error=detail) if hint else detail


def _get_request_error_detail(error):
	"""Return the error text, plus the API's own error message when the response body has one."""
	detail = str(error)
	fp = getattr(error, "fp", None)
	if fp is None:
		return detail
	try:
		body = fp.read()
		log.debug(body)
		data = json.loads(body.decode("utf-8"))
		# Most APIs nest the message under "error". Some, like Mistral, put it at the top level.
		err = data.get("error") or data.get("message") or data.get("detail")
	except Exception:
		return detail
	if isinstance(err, dict):
		err = _get_api_error_text(err)
	if err:
		detail += ". " + str(err)
	return detail


def post(**kwargs):
	"""Post to a URL and report status information back to NVDA.
	Keyword arguments are the same as those accepted by urllib.request.Request, except for timeout, quiet, and error_hints, which are handled separately.
	error_hints maps HTTP status codes to messages that replace the error details. Use {error} in a message to include them.
	"""
	import ui
	import tones

	# translators: error
	error = _("error")
	# Callers that report errors themselves (the computer-use loop, which may have
	# already abandoned this request) pass quiet=True so we raise instead of speaking.
	quiet = kwargs.pop("quiet", False)
	error_hints = kwargs.pop("error_hints", None)
	kwargs["method"] = "POST"
	if "timeout" in kwargs:
		timeout = kwargs.get("timeout", 10)
		del kwargs["timeout"]
	else:
		timeout = 10
	try:
		request = urllib.request.Request(**kwargs)
		response = urllib.request.urlopen(request, timeout=timeout).read()
	except IOError as i:
		if quiet:
			raise IOError(_describe_request_error(i, error_hints)) from i
		tones.beep(150, 200)
		# translators: message spoken when we can't connect (error with connection)
		error_connection = _("error making connection")
		if "Errno 11001" in str(i) or "Errno 10060" in str(i):
			ui.message(error_connection)
		elif "Errno 10061" in str(i):
			# translators: message spoken when the connection is refused by our target
			ui.message(_("error, connection refused by target"))
		else:
			detail = _describe_request_error(i, error_hints)
			ui.message(error + ": " + detail)
			raise ReportedError(detail) from i
		return
	except Exception as i:
		if quiet:
			raise
		tones.beep(150, 200)
		ui.message(error + ": " + str(i))
		return
	return response


class BaseDescriptionService:
	name = "unknown"
	DEFAULT_PROMPT = "Describe this image succinctly, but in as much detail as possible. If there is text, ensure it is included in your response exactly as shown."
	supported_formats = []
	description = "Another vision capable large language model"
	about_url = ""
	needs_api_key = True
	needs_base_url = False
	needs_configuration_dialog = True
	configurationPanel = None
	supports_computer_use = False
	always_listed = False  # True shows the service in menus before it is set up
	effort_levels = []
	error_hints = {}  # HTTP status code: message that replaces the error details, or includes them with {error}

	# Conversation management
	_active_conversation = None
	_conversations = {}  # image_hash: messages list

	@property
	def api_key(self):
		return ch.config[self.name].get("api_key")

	@api_key.setter
	def api_key(self, key):
		ch.config[self.name]["api_key"] = key

	@property
	def base_url(self):
		return ch.config[self.name]["base_url"]

	@base_url.setter
	def base_url(self, value):
		ch.config[self.name]["base_url"] = value

	@property
	def chosen_model(self):
		"""When a provider supports more than one model, like Ollama, this is the last one that was selected."""
		return ch.config[self.name]["chosen_model"]

	@chosen_model.setter
	def chosen_model(self, value):
		ch.config[self.name]["chosen_model"] = value

	@property
	def max_tokens(self):
		return ch.config[self.name]["max_tokens"]

	@max_tokens.setter
	def max_tokens(self, value):
		ch.config[self.name]["max_tokens"] = value

	@property
	def prompt(self):
		return ch.config[self.name]["prompt"] or self.DEFAULT_PROMPT

	@prompt.setter
	def prompt(self, value):
		ch.config[self.name]["prompt"] = value

	@property
	def effort(self):
		return ch.config[self.name].get("effort")

	@effort.setter
	def effort(self, value):
		ch.config[self.name]["effort"] = value

	@property
	def timeout(self):
		return ch.config[self.name]["timeout"]

	@timeout.setter
	def timeout(self, value):
		ch.config[self.name]["timeout"] = value

	@property
	def is_available(self):
		if not self.needs_api_key and not self.needs_base_url:
			return True
		if (self.needs_api_key and self.api_key) or (
			self.needs_base_url and self.base_url
		):
			return True
		return False

	@property
	def unavailable_message(self):
		"""Spoken when the user tries to use the service before setting it up."""
		# Translators: Message spoken when the user attempts to describe something but they haven't yet provided an API key or base URL
		return _("To describe content, you must provide an API key or base URL in the AI image describer category of the NVDA settings dialog. Please consult add-on help for more information")

	@property
	def cache_name(self):
		"""The name of the cache file. Override this if one service's models need separate caches."""
		return self.name

	def __str__(self):
		return f"{self.name}: {self.description}"

	def save_config(self):
		ch.config.write()

	def build_conversation_payload(self, messages, **kw):
		"""
		Convert a list of messages into the format this provider expects.
		The format of the messages parameter is:
		[
				{"role": "user", "content": "describe this image", "image": base64_data},
				{"role": "assistant", "content": "I see a cat..."},
				{"role": "user", "content": "what color is the cat?"},
		]
		This default implementation works for OpenAI-compatible APIs.
		You will need to override this method in child classes for providers with different formats.
		"""
		formatted_messages = []
		for msg in messages:
			if msg["role"] == "user" and msg.get("image"):
				# This is a user message with an image attached
				media_type = detect_image_media_type(msg["image"])
				formatted_msg = {
					"role": "user",
					"content": [
						{"type": "text", "text": msg["content"]},
						{
							"type": "image_url",
							"image_url": {
								"url": f"data:{media_type};base64,{msg['image']}"
							},
						},
					],
				}
			else:
				# a text-only message
				formatted_msg = {"role": msg["role"], "content": msg["content"]}
			formatted_messages.append(formatted_msg)
		payload = {
			"model": getattr(self, "internal_model_name", self.name),
			"messages": formatted_messages,
		}
		effective_max = kw.get("max_tokens", self.max_tokens)
		if effective_max is not None:
			payload[self._get_completion_token_param_name()] = effective_max
		return payload

	def _get_completion_token_param_name(self):
		"""Returns the output token field name for the chat completions request. Only the default build_conversation_payload calls this, so providers that override that method are unaffected."""
		netloc = urllib.parse.urlparse(self._get_conversation_url()).netloc.lower()
		if netloc == "api.openai.com":
			return "max_completion_tokens"
		return "max_tokens"

	def _get_conversation_headers(self):
		"""Get headers for API requests. Override if needed."""
		headers = {"Content-Type": "application/json"}
		if self.needs_api_key and self.api_key:
			headers["Authorization"] = f"Bearer {self.api_key}"
		return headers

	def _get_conversation_url(self):
		"""Get URL for API requests. Override if needed."""
		return "https://api.openai.com/v1/chat/completions"

	def _extract_conversation_response(self, response_json):
		"""Extract the assistant's response from API response. Override if needed."""
		return response_json["choices"][0]["message"]["content"]

	def start_conversation(
		self, image_path=None, initial_prompt=None, initial_response=None
	):
		"""Start a new conversation, optionally with an image"""
		messages = []
		if image_path and initial_prompt and initial_response:
			# We have an image/initial prompt and response i.e. a description
			image_hash = get_image_hash(image_path)
			base64_image = encode_image(image_path)
			messages = [
				{"role": "user", "content": initial_prompt, "image": base64_image},
				{"role": "assistant", "content": initial_response},
			]
			self._conversations[image_hash] = messages
			self._active_conversation = image_hash
		elif initial_prompt and initial_response:
			# Text only
			conversation_id = "text_chat_" + str(len(self._conversations))
			messages = [
				{"role": "user", "content": initial_prompt},
				{"role": "assistant", "content": initial_response},
			]
			self._conversations[conversation_id] = messages
			self._active_conversation = conversation_id
		else:
			# Empty conversation: edge case
			conversation_id = "empty_chat_" + str(len(self._conversations))
			self._conversations[conversation_id] = []
			self._active_conversation = conversation_id

	def add_to_conversation(
		self, user_message, image_path=None, include_original_image=True
	):
		"""Add user message and get AI response. Returns the AI's response."""
		if (
			not self._active_conversation
			or self._active_conversation not in self._conversations
		):
			# Translators: error when a follow-up message is sent without an active conversation.
			raise ValueError(_("No active conversation. Start one first."))
		messages = self._conversations[self._active_conversation].copy()
		new_message = {"role": "user", "content": user_message}
		if image_path:
			new_message["image"] = encode_image(image_path)
		elif include_original_image and messages:
			for msg in messages:
				if msg["role"] == "user" and msg.get("image"):
					new_message["image"] = msg["image"]
					break
		messages.append(new_message)
		ai_response = self._request_conversation(messages)
		messages.append({"role": "assistant", "content": ai_response})
		self._conversations[self._active_conversation] = messages
		return ai_response

	def _request_conversation(self, messages):
		"""Send the conversation and return the assistant's reply. Override for services that don't use HTTP."""
		payload = self.build_conversation_payload(messages)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
			error_hints=self.error_hints,
		)
		response_json = json.loads(response.decode("utf-8"))
		return self._extract_conversation_response(response_json)

	def has_conversation(self):
		"""Check if there's an active conversation for follow-ups"""
		return (
			self._active_conversation is not None
			and self._active_conversation in self._conversations
			and len(self._conversations[self._active_conversation]) > 0
		)

	def get_conversation_summary(self):
		"""Get a simple summary of the current conversation (for debugging)"""
		if not self.has_conversation():
			return "No active conversation"
		messages = self._conversations[self._active_conversation]
		return (
			f"Conversation with {len(messages)} messages (last: {messages[-1]['role']})"
		)

	def clear_conversation(self, conversation_id=None):
		"""Clear conversation state"""
		if conversation_id:
			if conversation_id in self._conversations:
				del self._conversations[conversation_id]
			if self._active_conversation == conversation_id:
				self._active_conversation = None
		else:
			self._conversations.clear()
			self._active_conversation = None

	def create_computer_session(self, task):
		raise NotImplementedError

	def process(self):
		pass  # implement in subclasses


def cached_description(func):
	"""
	Wraps a description service to provide caching of descriptions. That way, if the same image is
	processed multiple times, the description is only fetched once from the API.

	Usage (In a child of `BaseDescription`):
	```py
	@cached_description
	def process(self, image_path, *args, **kwargs):
			# your processing logic here
			# Safely omit anything having to do with caching, as this function does that for you.
			# note, however, that if there is an image in the cache, your function will never be called.
			return description
	```
	"""
	# TODO: remove fallback cache in later versions
	FALLBACK_CACHE_NAME = "images"

	@functools.wraps(func)
	def wrapper(self, image_path, *args, **kw):
		is_cache_enabled = kw.get("cache_descriptions", True)
		base64_image = encode_image(image_path)
		# (optionally) read the cache
		if is_cache_enabled:
			cache.read_cache(self.cache_name)
			description = cache.cache[self.cache_name].get(base64_image)
			if description is None and self.cache_name == self.name:
				# TODO: remove fallback cache in later versions
				cache.read_cache(FALLBACK_CACHE_NAME)
				description = cache.cache[FALLBACK_CACHE_NAME].get(base64_image)
			if description is not None:
				log.debug(
					f"Cache hit. Using cached description for {image_path} from {self.name}"
				)
				# Start a conversation in case the user wishes to follow-up
				self.start_conversation(image_path, self.prompt, description)
				return description
		# delegate to the wrapped description service
		log.debug(f"Cache miss. Fetching description for {image_path} from {self.name}")
		description = func(self, image_path, **kw)
		# (optionally) update the cache
		if is_cache_enabled and description:
			cache.read_cache(self.cache_name)
			cache.cache[self.cache_name][base64_image] = description
			cache.write_cache(self.cache_name)
		return description

	return wrapper


# OpenAI's reference computer use helpers turn each 100 units of scroll distance into one wheel click.
OPENAI_SCROLL_DISTANCE_PER_CLICK = 100
# OpenAI click buttons whose names differ from ours. "back" and "forward" match.
OPENAI_MOUSE_BUTTONS = {"wheel": "middle"}
# OpenAI's wait action has no duration. Its reference computer use helpers wait this long.
OPENAI_WAIT_SECONDS = 2


def _normalize_openai_action(raw):
	"""Normalize an OpenAI Responses API computer_call action to our internal format.

	OpenAI uses:
	- "click" type with a "button" field (left, right, wheel, back, forward) and "coordinate": [x, y]
	- "keypress" type with a "keys": [...] array; on mouse actions, "keys" lists keys held during the action
	- "scroll" type with "scroll_x" / "scroll_y" distances, where positive means right or down
	- "coordinate": [x, y] instead of separate x/y fields
	- "drag" type with a "path": [[x, y], ...] or [{"x": x, "y": y}, ...] array,
	  using only the first and last point since we don't replay intermediate waypoints

	We also handle the alternative format where the action type is the dict key
	rather than a "type" field value.
	"""
	action = dict(raw)
	# Detect format where action type is the key, not a "type" field value
	# e.g. {"left_click": {"x": 100, "y": 200}}
	if not action.get("type"):
		for key, val in list(action.items()):
			if isinstance(val, dict):
				action["type"] = key
				action.update(val)
				del action[key]
				break
	t = action.get("type", "")
	if t == "click":
		button = action.pop("button", "left")
		action["type"] = f"{OPENAI_MOUSE_BUTTONS.get(button, button)}_click"
	coord = action.pop("coordinate", None)
	if coord and len(coord) >= 2:
		action["x"] = coord[0]
		action["y"] = coord[1]
	start = action.pop("start_coordinate", None)
	if start and len(start) >= 2:
		action["startX"] = start[0]
		action["startY"] = start[1]
	end = action.pop("end_coordinate", None)
	if end and len(end) >= 2:
		action["endX"] = end[0]
		action["endY"] = end[1]
	path = action.pop("path", None)
	if path and len(path) >= 2:

		def _point(p):
			if isinstance(p, dict):
				return p["x"], p["y"]
			return p[0], p[1]

		action["type"] = "left_click_drag"
		action["startX"], action["startY"] = _point(path[0])
		action["endX"], action["endY"] = _point(path[-1])
	if action.get("type") == "keypress":
		action["type"] = "key"
	if action.get("type") == "wait":
		action.setdefault("duration", OPENAI_WAIT_SECONDS)
	keys = action.pop("keys", None)
	if keys:
		names = [k.lower() for k in keys]
		# On mouse actions, keys are held down for the duration of the action (e.g. ctrl+click).
		if action.get("type") == "key":
			action["key"] = "+".join(names)
		else:
			action["hold_keys"] = names
	_normalize_openai_scroll(action)
	return action


def _normalize_openai_scroll(action):
	"""Turn scroll fields into a direction and a wheel click count. scroll_x / scroll_y are distances,
	and ActionRunner scrolls one axis per action, so vertical wins when the model sends both."""
	if "scroll_direction" in action:
		action["direction"] = action.pop("scroll_direction")
	if "scroll_distance" in action:
		action["amount"] = action.pop("scroll_distance")
	if "scroll_x" not in action and "scroll_y" not in action:
		return
	scroll_x = action.pop("scroll_x", None) or 0
	scroll_y = action.pop("scroll_y", None) or 0
	if scroll_y:
		distance = scroll_y
		action["direction"] = "down" if scroll_y > 0 else "up"
	elif scroll_x:
		distance = scroll_x
		action["direction"] = "right" if scroll_x > 0 else "left"
	else:
		action["amount"] = 0
		return
	action["amount"] = max(1, round(abs(distance) / OPENAI_SCROLL_DISTANCE_PER_CLICK))


class OpenAIComputerSession:
	"""Per-task conversation state for OpenAI computer use (Responses API)."""

	def __init__(self, service, task):
		self._service = service
		self._task = task
		self._previous_response_id = None

	def step(
		self,
		screenshot_b64,
		capture_w,
		capture_h,
		tool_results,
		injected_text,
		focus=None,
	):
		focus_text = format_focus_context(focus) if focus else ""
		headers = {
			"Authorization": f"Bearer {self._service.api_key}",
			"Content-Type": "application/json",
		}
		if tool_results:
			input_items = [
				{
					"type": "computer_call_output",
					"call_id": tr["call_id"],
					"output": {
						"type": "computer_screenshot",
						"image_url": f"data:image/png;base64,{screenshot_b64}",
						"detail": "original",
					},
					"acknowledged_safety_checks": tr.get("safety_checks", []),
				}
				for tr in tool_results
			]
			if focus_text:
				input_items.append(
					{
						"type": "message",
						"role": "user",
						"content": [{"type": "input_text", "text": focus_text}],
					}
				)
		elif injected_text:
			# The model yielded and the user sent a follow-up
			# The computer tool rejects an input_image once a previous response exists, so we need to rely on the
			# model to request one when it needs to see the screen
			input_items = []
		else:
			input_items = [
				{
					"type": "message",
					"role": "user",
					"content": [
						{"type": "input_text", "text": self._task},
					]
					+ (
						[{"type": "input_text", "text": focus_text}]
						if focus_text
						else []
					)
					+ [
						{
							"type": "input_image",
							"image_url": f"data:image/png;base64,{screenshot_b64}",
							"detail": "original",
						},
					],
				}
			]
		if injected_text:
			input_items.append(
				{
					"type": "message",
					"role": "user",
					"content": [{"type": "input_text", "text": injected_text}],
				}
			)
		payload = {
			"model": self._service.internal_model_name,
			"tools": [{"type": "computer"}],
			"input": input_items,
			"instructions": SYSTEM_PROMPT,
		}
		if self._previous_response_id is not None:
			payload["previous_response_id"] = self._previous_response_id
		if self._service.effort_levels and self._service.effort:
			payload["reasoning"] = {"effort": self._service.effort}
		raw = post(
			url=OPENAI_RESPONSES_URL,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self._service.timeout,
			quiet=True,
		)
		data = json.loads(raw.decode("utf-8"))
		log.debug(f"OpenAI computer use response: {json.dumps(data)}")
		text = ""
		actions = []
		for item in data.get("output", []):
			if item.get("type") == "message":
				for block in item.get("content", []):
					if block.get("type") == "output_text":
						text += block.get("text", "")
			elif item.get("type") == "computer_call":
				call_id = item.get("call_id", "")
				safety_checks = item.get("pending_safety_checks", [])
				for raw_action in item.get("actions", []):
					log.debug(f"Computer call action raw: {raw_action}")
					action = _normalize_openai_action(raw_action)
					action["call_id"] = call_id
					action["safety_checks"] = safety_checks
					actions.append(action)
		is_complete = data.get("stop_reason") == "completed" and not actions
		return StepResult(text, actions, is_complete, pending=data.get("id"))

	def save(self, step_result):
		if step_result.pending is not None:
			self._previous_response_id = step_result.pending


class BaseGPT(BaseDescriptionService):
	supported_formats = [
		".gif",
		".jpeg",
		".jpg",
		".png",
		".webp",
	]
	needs_api_key = True
	openai_url = "https://api.openai.com/v1/chat/completions"

	def _get_conversation_headers(self):
		headers = {"Content-Type": "application/json", "User-Agent": "curl/8.4.0"}
		if self.needs_api_key:
			headers["Authorization"] = f"Bearer {self.api_key}"
		return headers

	def _get_conversation_url(self):
		return getattr(self, "openai_url", "https://api.openai.com/v1/chat/completions")

	def build_conversation_payload(self, messages, **kw):
		payload = super().build_conversation_payload(messages, **kw)
		if self.effort_levels and self.effort:
			payload["reasoning_effort"] = self.effort
		return payload

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
			error_hints=self.error_hints,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			import ui

			# Translators: spoken when the model sends back an empty description.
			ui.message(_("The model returned an empty response."))
			return
		self.start_conversation(image_path, prompt, content)
		return content

	def create_computer_session(self, task):
		return OpenAIComputerSession(self, task)


class GPT54(BaseGPT):
	name = "GPT-5.4"
	description = _(
		# translators: the description for the GPT-5.4 model in the configuration dialog
		"OpenAI's latest flagship model with advanced reasoning, vision, and a 400k token context window."
	)
	about_url = "https://platform.openai.com/docs/models/gpt-5.4"
	internal_model_name = "gpt-5.4"
	supports_computer_use = True
	effort_levels = ['none', 'low', 'medium', 'high', 'xhigh']


class GPT54Mini(BaseGPT):
	name = "GPT-5.4 mini"
	description = _(
		# translators: the description for the GPT-5.4 mini model in the configuration dialog
		"A fast, affordable variant of GPT-5.4 with vision support and a 400k token context window."
	)
	about_url = "https://platform.openai.com/docs/models/gpt-5.4-mini"
	internal_model_name = "gpt-5.4-mini"
	supports_computer_use = True
	effort_levels = ['none', 'low', 'medium', 'high', 'xhigh']


class GPT55(BaseGPT):
	name = "GPT-5.5"
	description = _(
		# translators: the description for the GPT-5.5 model in the configuration dialog
		"OpenAI's frontier model for complex professional work, with a new class of intelligence for coding, vision, and agentic tasks. Supports image input and a 1M token context window."
	)
	about_url = "https://platform.openai.com/docs/models/gpt-5.5"
	internal_model_name = "gpt-5.5"
	supports_computer_use = True
	effort_levels = ['none', 'low', 'medium', 'high', 'xhigh']


class GPT55Pro(BaseGPT):
	name = "GPT-5.5 pro"
	description = _(
		# translators: the description for the GPT-5.5 pro model in the configuration dialog
		"A higher-compute variant of GPT-5.5 that thinks harder for smarter and more precise responses on complex, high-stakes workloads. Supports image input and a 1M token context window."
	)
	about_url = "https://platform.openai.com/docs/models/gpt-5.5-pro"
	internal_model_name = "gpt-5.5-pro"
	supports_computer_use = True
	effort_levels = ['medium', 'high', 'xhigh']


class GPT6Astra(BaseGPT):
	name = "GPT-6 Astra"
	description = _(
		# translators: the description for the GPT-6 Astra model in the configuration dialog
		"OpenAI's most capable model for the most demanding work, such as complex reasoning, coding, and computer control. Supports image input and a 1M token context window. Costs more than the other GPT-6 models."
	)
	about_url = "https://developers.openai.com/api/docs/models/gpt-6-astra"
	internal_model_name = "gpt-6-astra"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']


class GPT61Sol(BaseGPT):
	name = "GPT-6.1 Sol"
	description = _(
		# translators: the description for the GPT-6.1 Sol model in the configuration dialog
		"Close to GPT-6 Astra on complex work at a lower cost. Supports image input and a 1M token context window."
	)
	about_url = "https://developers.openai.com/api/docs/models/gpt-6.1-sol"
	internal_model_name = "gpt-6.1-sol"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']


class GPT61Terra(BaseGPT):
	name = "GPT-6.1 Terra"
	description = _(
		# translators: the description for the GPT-6.1 Terra model in the configuration dialog
		"A fast, affordable GPT-6.1 model at half the price of GPT-6.1 Sol. Supports image input and a 1M token context window."
	)
	about_url = "https://developers.openai.com/api/docs/models/gpt-6.1-terra"
	internal_model_name = "gpt-6.1-terra"
	supports_computer_use = True
	effort_levels = ['none', 'low', 'medium', 'high', 'xhigh', 'max']


class GPT6Luna(BaseGPT):
	name = "GPT-6 Luna"
	description = _(
		# translators: the description for the GPT-6 Luna model in the configuration dialog
		"OpenAI's lowest cost GPT-6 model, for high-volume work where price matters most. Supports image input and a 1M token context window."
	)
	about_url = "https://developers.openai.com/api/docs/models/gpt-6-luna"
	internal_model_name = "gpt-6-luna"
	supports_computer_use = True
	effort_levels = ['none', 'low', 'medium', 'high', 'xhigh', 'max']


class OpenRouter(BaseGPT):
	name = "OpenRouter"
	description = _(
		# translators: the description for OpenRouter in the model configuration dialog
		"Access to many AI models with one account, including free ones. Sign in to get started, or enter your own API key to use paid models."
	)
	about_url = "https://openrouter.ai/models"
	openai_url = "https://openrouter.ai/api/v1/chat/completions"
	models_url = "https://openrouter.ai/api/v1/models"
	FREE_ROUTER = "openrouter/free"
	always_listed = True

	@property
	def internal_model_name(self):
		return self.chosen_model or self.FREE_ROUTER

	@property
	def error_hints(self):
		hints = {
			# Translators: spoken when OpenRouter rejects the user's API key. Use the same names as the translated settings.
			401: _("OpenRouter did not accept your API key. Open NVDA settings, AI Content Describer, Manage models, OpenRouter, and press Sign in to OpenRouter."),
		}
		if self.internal_model_name == self.FREE_ROUTER or self.internal_model_name.endswith(":free"):
			# Translators: spoken when there are too many requests to a free OpenRouter model. {error} is the error from OpenRouter. The text in quotes is the name of a setting on the OpenRouter website.
			hints[429] = _('{error}. If "Allow free endpoints that train on request data" is off in your OpenRouter privacy settings, turning it on may make more free models available. Free providers could then use your images and prompts to train AI.')
		return hints

	@property
	def unavailable_message(self):
		# Translators: spoken when the user tries to use OpenRouter before signing in. Use the same names as the translated settings.
		return _("To use OpenRouter for free, sign in first. Open NVDA settings, AI Content Describer, Manage models, OpenRouter, and press Sign in to OpenRouter.")

	@property
	def cache_name(self):
		# Model IDs contain characters that Windows does not allow in filenames.
		return f"{self.name} {urllib.parse.quote(self.internal_model_name, safe='')}"

	def list_model_names(self):
		"""Return the IDs of models that turn images into text, with free models first. Raises an exception on failure."""
		with urllib.request.urlopen(self.models_url, timeout=self.timeout) as response:
			models = json.loads(response.read().decode("utf-8"))["data"]

		def is_paid(model):
			pricing = model["pricing"]
			return float(pricing["prompt"]) != 0 or float(pricing["completion"]) != 0

		vision_models = [
			model
			for model in models
			if "image" in model["architecture"]["input_modalities"]
			and model["architecture"]["output_modalities"] == ["text"]
		]
		vision_models.sort(key=lambda model: (model["id"] != self.FREE_ROUTER, is_paid(model), model["id"]))
		return [model["id"] for model in vision_models]

	def _extract_conversation_response(self, response_json):
		# OpenRouter can return an error with HTTP status 200.
		choice = (response_json.get("choices") or [{}])[0]
		error = response_json.get("error") or choice.get("error")
		if error:
			raise RuntimeError(_get_api_error_text(error))
		content = (choice.get("message") or {}).get("content")
		if content:
			return content
		if choice.get("finish_reason") == "length":
			# Translators: error reported when a model reaches its token limit before it writes an answer. Use the same name as the translated Maximum tokens setting.
			raise RuntimeError(_("The model ran out of tokens before it could answer. Increase Maximum tokens or choose another model."))
		# Translators: error reported when a model's response has no text
		raise RuntimeError(_("The model returned no text. Try again or choose another model."))


class GoogleGemini(BaseDescriptionService):
	supported_formats = [
		".jpeg",
		".jpg",
		".png",
	]
	needs_api_key = True

	def build_conversation_payload(self, messages, **kw):
		"""Override for Gemini's contents/parts format"""
		contents = []
		for msg in messages:
			parts = [{"text": msg["content"]}]
			if msg.get("image"):
				parts.insert(
					0,
					{"inline_data": {"mime_type": "image/jpeg", "data": msg["image"]}},
				)
			role = msg["role"]
			if role == "assistant":
				role = "model"  # Google refers to the assistant role as "model"
			contents.append({"role": role, "parts": parts})
		gen_config = {}
		effective_max = kw.get("max_tokens", self.max_tokens)
		if effective_max is not None:
			gen_config["maxOutputTokens"] = effective_max
		return {"contents": contents, "generationConfig": gen_config}

	def _get_conversation_url(self):
		return f"https://generativelanguage.googleapis.com/v1beta/models/{self.internal_model_name}:generateContent"

	def _get_conversation_headers(self):
		headers = {"Content-Type": "application/json"}
		if self.api_key:
			headers["x-goog-api-key"] = self.api_key
		return headers

	def _extract_conversation_response(self, response_json):
		if "error" in response_json:
			import ui

			# translators: message spoken when Google gemini encounters an error with the format or content of the input.
			ui.message(
				_("Gemini encountered an error: {code}, {msg}").format(
					code=response_json["error"]["code"],
					msg=response_json["error"]["message"],
				)
			)
			return ""
		try:
			return response_json["candidates"][0]["content"]["parts"][0]["text"]
		except (KeyError, IndexError):
			import ui

			# translators: message spoken when a Gemini thinking model uses all its tokens for reasoning, leaving nothing for the visible response. The user should increase max tokens in settings.
			ui.message(
				_(
					"The model used all available tokens for reasoning and returned no visible response. Try increasing the max tokens setting."
				)
			)
			return ""

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			return
		self.start_conversation(image_path, prompt, content)
		return content


class Gemini2_5Flash(GoogleGemini):
	name = "Google Gemini 2.5 Flash"
	internal_model_name = "gemini-2.5-flash"
	description = _(
		# translators: the description for Google's Gemini 2.5 Flash model, as shown in the configuration dialog.
		"Gemini 2.5 Flash delivers fast performance for complex tasks. Ideal for tasks like summarization, chat applications, data extraction, and captioning."
	)
	about_url = "https://deepmind.google/models/gemini/flash/"


class Gemini2_5FlashLite(GoogleGemini):
	name = "Google Gemini 2.5 Flash-Lite"
	internal_model_name = "gemini-2.5-flash-lite"
	description = _(
		# translators: the description for Google's Gemini 2.5 Flash-Lite model, as shown in the configuration dialog.
		"Gemini 2.5 Flash-Lite is optimized for cost efficiency and low latency while maintaining strong performance."
	)
	about_url = "https://deepmind.google/models/gemini/flash-lite/"


class Gemini2_5Pro(GoogleGemini):
	name = "Google Gemini 2.5 Pro"
	internal_model_name = "gemini-2.5-pro"
	description = _(
		# translators: the description for Google's Gemini 2.5 Pro model, as shown in the configuration dialog.
		"Gemini 2.5 Pro models are capable of reasoning through their thoughts before responding, resulting in enhanced performance and improved accuracy. Best for coding and complex tasks."
	)
	about_url = "https://deepmind.google/models/gemini/pro/"


class Gemini3_1FlashLite(GoogleGemini):
	name = "Google Gemini 3.1 Flash-Lite"
	internal_model_name = "gemini-3.1-flash-lite"
	description = _(
		# translators: the description for Google's Gemini 3.1 Flash-Lite model, as shown in the configuration dialog.
		"Gemini 3.1 Flash-Lite is optimized for cost efficiency and low latency in high-frequency tasks."
	)
	about_url = "https://deepmind.google/models/gemini/flash-lite/"


class Gemini3_1ProPreview(GoogleGemini):
	name = "Google Gemini 3.1 Pro Preview"
	internal_model_name = "gemini-3.1-pro-preview"
	description = _(
		# translators: the description for Google's Gemini 3.1 Pro Preview model, as shown in the configuration dialog.
		"Gemini 3.1 Pro is Google's latest reasoning-first model for complex agentic workflows, with enhanced performance and accuracy."
	)
	about_url = "https://deepmind.google/models/gemini/pro/"


class Gemini3_5Flash(GoogleGemini):
	name = "Google Gemini 3.5 Flash"
	internal_model_name = "gemini-3.5-flash"
	description = _(
		# translators: the description for Google's Gemini 3.5 Flash model, as shown in the configuration dialog.
		"Gemini 3.5 Flash is Google's latest and most capable Flash model, with faster response times and reduced latency. Ideal for tasks requiring both speed and quality."
	)
	about_url = "https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash"


class Gemini3_5FlashLite(GoogleGemini):
	name = "Google Gemini 3.5 Flash-Lite"
	internal_model_name = "gemini-3.5-flash-lite"
	description = _(
		# translators: the description for Google's Gemini 3.5 Flash-Lite model, as shown in the configuration dialog.
		"Gemini 3.5 Flash-Lite provides high throughput and cost efficiency for lightweight multimodal processing."
	)
	about_url = "https://deepmind.google/models/gemini/flash-lite/"


class Gemini3_6Flash(GoogleGemini):
	name = "Google Gemini 3.6 Flash"
	internal_model_name = "gemini-3.6-flash"
	description = _(
		# translators: the description for Google's Gemini 3.6 Flash model, as shown in the configuration dialog.
		"Gemini 3.6 Flash offers balanced speed and accuracy for multimodal understanding and captioning."
	)
	about_url = "https://deepmind.google/models/gemini/flash/"


class Gemini3_7Flash(GoogleGemini):
	name = "Google Gemini 3.7 Flash"
	internal_model_name = "gemini-3.7-flash"
	description = _(
		# translators: the description for Google's Gemini 3.7 Flash model, as shown in the configuration dialog.
		"Gemini 3.7 Flash combines high-speed processing with advanced multimodal capabilities and visual reasoning."
	)
	about_url = "https://deepmind.google/models/gemini/flash/"


class Gemini3_8Flash(GoogleGemini):
	name = "Google Gemini 3.8 Flash"
	internal_model_name = "gemini-3.8-flash"
	description = _(
		# translators: the description for Google's Gemini 3.8 Flash model, as shown in the configuration dialog.
		"Gemini 3.8 Flash delivers high-performance multimodal reasoning with fast response times."
	)
	about_url = "https://deepmind.google/models/gemini/flash/"


class Gemini4Hydrogen(GoogleGemini):
	name = "Google Gemini 4 Hydrogen"
	internal_model_name = "gemini-4-hydrogen"
	description = _(
		# translators: the description for Google's Gemini 4 Hydrogen model, as shown in the configuration dialog.
		"Gemini 4 Hydrogen is Google's fast, lower-cost Gemini 4 model for everyday tasks, with a 1M token context window."
	)
	about_url = "https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-hydrogen/"


class Gemini4Argon(GoogleGemini):
	name = "Google Gemini 4 Argon"
	internal_model_name = "gemini-4-argon"
	description = _(
		# translators: the description for Google's Gemini 4 Argon model, as shown in the configuration dialog.
		"Gemini 4 Argon is Google's frontier model for complex, multi-step work. It requires the paid tier of the Gemini API."
	)
	about_url = "https://blog.google/innovation-and-ai/technology/developers-tools/build-with-gemini-4-argon/"


class Gemini4Carbon(GoogleGemini):
	name = "Google Gemini 4 Carbon"
	internal_model_name = "gemini-4-carbon"
	description = _(
		# translators: the description for Google's Gemini 4 Carbon model, as shown in the configuration dialog.
		"Gemini 4 Carbon is Google's most capable model, for hard, multi-step reasoning. It thinks longer than Gemini 4 Argon, so responses are slower."
	)
	about_url = "https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-4-carbon-now-available/"


ANTHROPIC_COMPUTER_TOOLSET = "computer_toolset_20260801"
# Visual-token budget for Claude 4.7 and later. The toolset rejects larger screenshots and the
# computer tool shrinks them, which moves the model's coordinates off our image.
ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS = 4784
# Toolset members that ActionRunner can't perform. Disabling them keeps the model from asking.
ANTHROPIC_TOOLSET_DISABLED_MEMBERS = (
	"zoom",
	"left_mouse_down",
	"left_mouse_up",
	"hold_key",
	"cursor_position",
)
# Editing earlier messages invalidates replayed thinking blocks. History is append-only, but if a
# request ever differs from the replayed prefix, this beta drops those blocks instead of failing.
ANTHROPIC_THINKING_BINDING_BETA = "thinking-binding-controls-2026-08-01"
ANTHROPIC_CONTEXT_MANAGEMENT_BETA = "context-management-2025-06-27"
# Computer use actions that can carry modifier keys to hold down.
ANTHROPIC_MOUSE_ACTIONS = (
	"left_click",
	"right_click",
	"middle_click",
	"double_click",
	"triple_click",
	"left_click_drag",
	"mouse_move",
	"scroll",
)
# Old screenshots are cleared on the server, never from our history: client-side edits invalidate
# thinking on Claude 5.1 and later, and server-side clearing does not. Clearing in batches (every
# 15 tool results, keeping the last 3) follows Anthropic's computer use guidance. Each clear
# rewrites the prompt cache, so it only runs when it frees at least clear_at_least tokens.
ANTHROPIC_CLEAR_OLD_SCREENSHOTS = {
	"type": "clear_tool_uses_20250919",
	"trigger": {"type": "tool_uses", "value": 15},
	"keep": {"type": "tool_uses", "value": 3},
	"clear_at_least": {"type": "input_tokens", "value": 10000},
}


def _normalize_anthropic_action(action_type, inp, call_id):
	"""Convert an Anthropic computer use action to our internal format.

	The computer tool puts the action name in input["action"] and the toolset puts it in the
	tool_use block's name. Both use the same input fields.
	"""
	action = {
		"type": "move" if action_type == "mouse_move" else action_type,
		"call_id": call_id,
		"safety_checks": [],
	}
	coord = inp.get("coordinate")
	if action_type == "left_click_drag":
		start = inp.get("start_coordinate")
		if start and coord:
			action["startX"], action["startY"] = start[0], start[1]
			action["endX"], action["endY"] = coord[0], coord[1]
	elif coord:
		action["x"], action["y"] = coord[0], coord[1]
	if action_type == "key":
		action["key"] = inp.get("text", "")
		action["repeat"] = inp.get("repeat", 1)
	elif action_type == "type":
		action["text"] = inp.get("text", "")
	elif action_type in ANTHROPIC_MOUSE_ACTIONS:
		# Modifiers held during a click, drag, or scroll, such as "ctrl" or "ctrl+shift". The
		# toolset and computer_20251124 put them in "text"; computer_20250124 clicks use "key".
		modifiers = inp.get("text") or inp.get("key")
		if modifiers:
			action["hold_keys"] = [m.strip().lower() for m in modifiers.split("+") if m.strip()]
	if "duration" in inp and action_type == "wait":
		action["duration"] = inp["duration"]
	if action_type == "scroll":
		action["direction"] = inp.get("scroll_direction", "down")
		action["amount"] = inp.get("scroll_amount", 3)
	return action


class AnthropicComputerSession:
	"""Per-task conversation state for Anthropic computer use."""

	@property
	def _uses_toolset(self):
		return self._service._computer_use_tool_type == ANTHROPIC_COMPUTER_TOOLSET

	def __init__(self, service, task):
		self._service = service
		self._task = task
		self._history = []

	def _build_user_turn(self, screenshot_b64, tool_results, injected_text, focus_text):
		"""Return the user-turn dict for this step, or None if there's nothing to add."""
		if not self._history:
			content = [
				{"type": "text", "text": self._task},
				{
					"type": "image",
					"source": {
						"type": "base64",
						"media_type": "image/png",
						"data": screenshot_b64,
					},
				},
			]
			if focus_text:
				content.insert(1, {"type": "text", "text": focus_text})
			return {"role": "user", "content": content}
		screenshot = {
			"type": "image",
			"source": {
				"type": "base64",
				"media_type": "image/png",
				"data": screenshot_b64,
			},
		}
		content_blocks = []
		for tr in tool_results or []:
			block = {"type": "tool_result", "tool_use_id": tr["call_id"]}
			if tr.get("status", ACTION_OK) == ACTION_OK:
				block["content"] = [{"type": "text", "text": tr["compact_result"]}]
			else:
				block["is_error"] = True
				block["content"] = tr["compact_result"]
			if self._uses_toolset:
				block["toolset_name"] = "computer"
			content_blocks.append(block)
		# One screenshot per turn shows the screen after the whole batch. Anthropic's docs attach it
		# to the last result; when that result is an error, it goes after the results instead.
		if content_blocks:
			last = content_blocks[-1]
			if last.get("is_error"):
				content_blocks.append(screenshot)
			else:
				last["content"].append(screenshot)
		if focus_text and content_blocks:
			content_blocks.append({"type": "text", "text": focus_text})
		if injected_text:
			content_blocks.append({"type": "text", "text": injected_text})
		if not content_blocks:
			return None
		return {"role": "user", "content": content_blocks}

	def step(
		self,
		screenshot_b64,
		capture_w,
		capture_h,
		tool_results,
		injected_text,
		focus=None,
	):
		focus_text = format_focus_context(focus) if focus else ""
		new_user_turn = self._build_user_turn(
			screenshot_b64, tool_results, injected_text, focus_text
		)
		messages = self._history + ([new_user_turn] if new_user_turn else [])
		headers = {
			"x-api-key": self._service.api_key,
			"anthropic-version": "2023-06-01",
			"Content-Type": "application/json",
		}
		payload = {
			"model": self._service.internal_model_name,
			"max_tokens": 16384
			if self._service._thinks_by_default or self._service._adaptive_thinking_opt_in
			else 4096,
			"system": SYSTEM_PROMPT,
			"messages": messages,
			"context_management": {"edits": [ANTHROPIC_CLEAR_OLD_SCREENSHOTS]},
			# Each turn resends the whole history, so cache it up to the newest block. History is
			# append-only, so the next turn reads everything before what it adds.
			"cache_control": {"type": "ephemeral"},
		}
		if self._service.effort_levels and self._service.effort:
			payload["output_config"] = {"effort": self._service.effort}
		if self._uses_toolset:
			headers["anthropic-beta"] = ",".join(
				(ANTHROPIC_THINKING_BINDING_BETA, ANTHROPIC_CONTEXT_MANAGEMENT_BETA)
			)
			payload["tools"] = [
				{
					"type": ANTHROPIC_COMPUTER_TOOLSET,
					"configs": {
						member: {"enabled": False}
						for member in ANTHROPIC_TOOLSET_DISABLED_MEMBERS
					},
				}
			]
			payload["thinking"] = {
				"type": "adaptive",
				"block_binding": {"prefix_mismatch_behavior": "drop_block"},
			}
		else:
			headers["anthropic-beta"] = ",".join(
				(self._service._computer_use_beta, ANTHROPIC_CONTEXT_MANAGEMENT_BETA)
			)
			payload["tools"] = [
				{
					"type": self._service._computer_use_tool_type,
					"name": "computer",
					"display_width_px": capture_w,
					"display_height_px": capture_h,
				}
			]
			if self._service._adaptive_thinking_opt_in:
				payload["thinking"] = {"type": "adaptive"}
		raw = post(
			url="https://api.anthropic.com/v1/messages",
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self._service.timeout,
			quiet=True,
		)
		data = json.loads(raw.decode("utf-8"))
		applied_edits = (data.get("context_management") or {}).get("applied_edits")
		if applied_edits:
			log.debug(f"Anthropic computer use cleared old tool results: {applied_edits}")
		usage = data.get("usage") or {}
		log.debug(
			"Anthropic computer use tokens: input %s, cache read %s, cache write %s",
			usage.get("input_tokens"),
			usage.get("cache_read_input_tokens"),
			usage.get("cache_creation_input_tokens"),
		)
		text = ""
		actions = []
		for block in data.get("content", []):
			if block.get("type") == "text":
				text += block.get("text", "")
			elif block.get("type") != "tool_use":
				continue
			elif self._uses_toolset and block.get("toolset_name") == "computer":
				actions.append(
					_normalize_anthropic_action(
						block.get("name", ""), block.get("input", {}), block.get("id", "")
					)
				)
			elif not self._uses_toolset and block.get("name") == "computer":
				inp = block.get("input", {})
				actions.append(
					_normalize_anthropic_action(
						inp.get("action", ""), inp, block.get("id", "")
					)
				)
		assistant_turn = {"role": "assistant", "content": data.get("content", [])}
		is_complete = data.get("stop_reason") == "end_turn" and not actions
		pending = [t for t in (new_user_turn, assistant_turn) if t]
		return StepResult(text, actions, is_complete, pending=pending)

	def save(self, step_result):
		self._history.extend(step_result.pending)


class Anthropic(BaseDescriptionService):
	supported_formats = [".jpeg", ".jpg", ".png", ".gif", ".webp"]
	# Models that run adaptive thinking when the request omits the thinking parameter.
	# Thinking tokens count against max_tokens, so these need more headroom.
	_thinks_by_default = False
	# Models that support adaptive thinking but leave it off unless the request asks for it.
	# Computer control turns it on, since Anthropic tunes these models for computer use with thinking.
	_adaptive_thinking_opt_in = False

	def build_conversation_payload(self, messages, **kw):
		"""Override for Anthropic's message format with content arrays"""
		formatted_messages = []
		for msg in messages:
			content = [{"type": "text", "text": msg["content"]}]
			if msg.get("image"):
				content.insert(
					0,
					{
						"type": "image",
						"source": {
							"type": "base64",
							"media_type": detect_image_media_type(msg["image"]),
							"data": msg["image"],
						},
					},
				)
			formatted_messages.append({"role": msg["role"], "content": content})
		effective_max = kw.get("max_tokens", self.max_tokens)
		payload = {
			"model": self.internal_model_name,
			"messages": formatted_messages,
			"max_tokens": effective_max if effective_max is not None else 32768,
		}
		if self.effort_levels and self.effort:
			payload["output_config"] = {"effort": self.effort}
		return payload

	def _get_conversation_url(self):
		return "https://api.anthropic.com/v1/messages"

	def _get_conversation_headers(self):
		return {
			"User-Agent": "curl/8.4.0",
			"Content-Type": "application/json",
			"x-api-key": self.api_key,
			"anthropic-version": "2023-06-01",
		}

	def _extract_conversation_response(self, response_json):
		if response_json.get("type") == "error":
			import ui

			# translators: message spoken when Claude encounters an error with the format or content of the input.
			ui.message(
				_("Claude encountered an error. {err}").format(
					err=response_json["error"]["message"]
				)
			)
			return ""
		for block in response_json.get("content", []):
			if block.get("type") == "text":
				return block["text"]
		return ""

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			return
		self.start_conversation(image_path, prompt, content)
		return content

	def create_computer_session(self, task):
		return AnthropicComputerSession(self, task)


class Claude4_5Sonnet(Anthropic):
	name = "Claude 4.5 Sonnet"
	description = _(
		# translators: the description for the Claude 4.5 Sonnet model in the model configuration dialog
		"Anthropic's Sonnet model with extended thinking and a balance of speed and intelligence."
	)
	about_url = "https://www.anthropic.com/claude/sonnet"
	internal_model_name = "claude-sonnet-4-5-20250929"
	supports_computer_use = True
	_computer_use_beta = "computer-use-2025-01-24"
	_computer_use_tool_type = "computer_20250124"
	_capture_max_long_edge = 1568
	_capture_max_pixels = 1_150_000


class Claude4_5Opus(Anthropic):
	name = "Claude 4.5 Opus"
	description = _(
		# translators: the description for the Claude 4.5 Opus model in the model configuration dialog
		"Anthropic's Opus model with extended thinking, for complex reasoning and analysis tasks."
	)
	about_url = "https://www.anthropic.com/claude/opus"
	internal_model_name = "claude-opus-4-5-20251101"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high']
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1568
	_capture_max_pixels = 1_150_000


class Claude4_6Sonnet(Anthropic):
	name = "Claude 4.6 Sonnet"
	description = _(
		# translators: the description for the Claude 4.6 Sonnet model in the model configuration dialog
		"Anthropic's Sonnet model that balances speed and intelligence. Features a 1M token context window and adaptive thinking."
	)
	about_url = "https://www.anthropic.com/claude/sonnet"
	internal_model_name = "claude-sonnet-4-6"
	supports_computer_use = True
	_adaptive_thinking_opt_in = True
	effort_levels = ['low', 'medium', 'high', 'max']
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1568
	_capture_max_pixels = 1_150_000


class Claude4_6Opus(Anthropic):
	name = "Claude 4.6 Opus"
	description = _(
		# translators: the description for the Claude 4.6 Opus model in the model configuration dialog
		"Anthropic's Opus model for agents, coding, and complex reasoning. Features a 1M token context window and adaptive thinking."
	)
	about_url = "https://www.anthropic.com/claude/opus"
	internal_model_name = "claude-opus-4-6"
	supports_computer_use = True
	_adaptive_thinking_opt_in = True
	effort_levels = ['low', 'medium', 'high', 'max']
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1568
	_capture_max_pixels = 1_150_000


class Claude4_7Opus(Anthropic):
	name = "Claude 4.7 Opus"
	description = _(
		# translators: the description for the Claude 4.7 Opus model in the model configuration dialog
		"Anthropic's Opus model with high-resolution vision support up to 3.75MP, adaptive thinking, and a 1M token context window."
	)
	about_url = "https://www.anthropic.com/claude/opus"
	internal_model_name = "claude-opus-4-7"
	supports_computer_use = True
	_adaptive_thinking_opt_in = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude4_8Opus(Anthropic):
	name = "Claude 4.8 Opus"
	description = _(
		# translators: the description for the Claude 4.8 Opus model in the model configuration dialog
		"Anthropic's refined Opus model with the same high-resolution vision, adaptive thinking, and 1M token context window as Claude 4.7 Opus."
	)
	about_url = "https://www.anthropic.com/claude/opus"
	internal_model_name = "claude-opus-4-8"
	supports_computer_use = True
	_adaptive_thinking_opt_in = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5Sonnet(Anthropic):
	name = "Claude 5 Sonnet"
	description = _(
		# translators: the description for the Claude 5 Sonnet model in the model configuration dialog
		"Anthropic's fast and affordable Sonnet model with high-resolution vision, adaptive thinking, and a 1M token context window."
	)
	about_url = "https://www.anthropic.com/claude/sonnet"
	internal_model_name = "claude-sonnet-5"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5Opus(Anthropic):
	name = "Claude 5 Opus"
	description = _(
		# translators: the description for the Claude 5 Opus model in the model configuration dialog
		"Anthropic's Opus model for complex reasoning and agentic tasks. Thinks by default, with high-resolution vision and a 1M token context window."
	)
	about_url = "https://www.anthropic.com/claude/opus"
	internal_model_name = "claude-opus-5"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5Fable(Anthropic):
	name = "Claude 5 Fable"
	description = _(
		# translators: the description for the Claude 5 Fable model in the model configuration dialog
		"Anthropic's frontier model above the Opus tier, for the most demanding reasoning and vision tasks. Thinking is always on. Higher cost than Opus."
	)
	about_url = "https://www.anthropic.com/claude/fable"
	internal_model_name = "claude-fable-5"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5_1Fable(Anthropic):
	name = "Claude 5.1 Fable"
	description = _(
		# translators: the description for the Claude 5.1 Fable model in the model configuration dialog
		"Anthropic's Fable model above the Opus tier, with stronger vision and computer use than Claude 5 Fable. Thinking is always on. Higher cost than Opus."
	)
	about_url = "https://www.anthropic.com/claude/fable"
	internal_model_name = "claude-fable-5-1"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_beta = "computer-use-2025-11-24"
	_computer_use_tool_type = "computer_20251124"
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5_2Fable(Anthropic):
	name = "Claude 5.2 Fable"
	description = _(
		# translators: the description for the Claude 5.2 Fable model in the model configuration dialog
		"Anthropic's most capable Fable model, for the most demanding reasoning and vision tasks. Faster and lower cost than Claude 5.1 Fable. Thinking is always on."
	)
	about_url = "https://www.anthropic.com/claude/fable"
	internal_model_name = "claude-fable-5-2"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_tool_type = ANTHROPIC_COMPUTER_TOOLSET
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5_5Haiku(Anthropic):
	name = "Claude 5.5 Haiku"
	description = _(
		# translators: the description for the Claude 5.5 Haiku model in the model configuration dialog
		"Anthropic's fast, low-cost Haiku model for quick descriptions and high-volume tasks. Thinks by default and has a 1M token context window."
	)
	about_url = "https://www.anthropic.com/claude/haiku"
	internal_model_name = "claude-haiku-5-5"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_tool_type = ANTHROPIC_COMPUTER_TOOLSET
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5_5Sonnet(Anthropic):
	name = "Claude 5.5 Sonnet"
	description = _(
		# translators: the description for the Claude 5.5 Sonnet model in the model configuration dialog
		"Anthropic's Sonnet model for everyday vision, coding, and agentic tasks, balancing speed and capability. Thinks by default, with high-resolution vision and a 1M token context window."
	)
	about_url = "https://www.anthropic.com/claude/sonnet"
	internal_model_name = "claude-sonnet-5-5"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_tool_type = ANTHROPIC_COMPUTER_TOOLSET
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


class Claude5_5Opus(Anthropic):
	name = "Claude 5.5 Opus"
	description = _(
		# translators: the description for the Claude 5.5 Opus model in the model configuration dialog
		"Anthropic's Opus model for complex reasoning, coding, and agentic tasks, priced below Claude 5 Opus. Thinking is always on, with high-resolution vision and a 1M token context window."
	)
	about_url = "https://www.anthropic.com/claude/opus"
	internal_model_name = "claude-opus-5-5"
	supports_computer_use = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_thinks_by_default = True
	_computer_use_tool_type = ANTHROPIC_COMPUTER_TOOLSET
	_capture_max_long_edge = 1920
	_capture_max_pixels = None
	_capture_max_visual_tokens = ANTHROPIC_HIGH_RES_MAX_VISUAL_TOKENS


def _claude_image_block(base64_image):
	return {
		"type": "image",
		"source": {"type": "base64", "media_type": detect_image_media_type(base64_image), "data": base64_image},
	}


def build_claude_cli_content(messages):
	"""Turn a stored conversation into one user message for Claude Code. Each distinct image is sent once."""
	content = []
	sent_images = set()
	for index, message in enumerate(messages):
		if index == len(messages) - 1:
			label = CLAUDE_CLI_CURRENT_LABEL
		elif message["role"] == "user":
			label = CLAUDE_CLI_EARLIER_USER_LABEL
		else:
			label = CLAUDE_CLI_EARLIER_ASSISTANT_LABEL
		content.append({"type": "text", "text": label})
		image = message.get("image")
		if image and image not in sent_images:
			sent_images.add(image)
			content.append(_claude_image_block(image))
		content.append({"type": "text", "text": message["content"]})
	return content


class ClaudeCodeCLI(BaseDescriptionService):
	name = "Local Claude CLI (uses your own login)"
	description = _(
		# translators: the description for the Local Claude CLI service in the model configuration dialog
		"Uses Claude Code installed on this computer with an existing Claude login, "
		"with no API key. Images and messages are sent online to the AI service set up in Claude Code, "
		"and your Claude plan's usage limits apply. "
		"The add-on never reads or stores your Claude login details."
	)
	about_url = "https://code.claude.com/docs/en/overview"
	supported_formats = [".jpeg", ".jpg", ".png", ".gif", ".webp"]
	needs_api_key = False
	always_listed = True
	effort_levels = ['low', 'medium', 'high', 'xhigh', 'max']
	_approval_lock = threading.Lock()
	_capture_max_long_edge = 1568
	_capture_max_pixels = 1_150_000

	@property
	def executable_path(self):
		return ch.config[self.name]["executable_path"]

	@executable_path.setter
	def executable_path(self, value):
		ch.config[self.name]["executable_path"] = value

	@property
	def approved_billing_hash(self):
		return ch.config[self.name]["approved_billing_hash"]

	@approved_billing_hash.setter
	def approved_billing_hash(self, value):
		ch.config[self.name]["approved_billing_hash"] = value

	@property
	def cache_name(self):
		return f"{self.name} {self.chosen_model}"

	@property
	def supports_computer_use(self):
		return self.chosen_model in CLAUDE_CLI_COMPUTER_USE_MODELS

	@property
	def cli_effort(self):
		return self.effort if self.chosen_model in CLAUDE_CLI_EFFORT_MODELS else None

	def _confirm_billing_variables(self, names):
		"""Ask on the main thread whether to continue while billing variables are set. Called from a worker thread."""
		if threading.current_thread() is threading.main_thread():
			raise RuntimeError("The charges warning must be requested from a worker thread")
		import gui
		import wx
		answer = []
		answered = threading.Event()

		def ask():
			try:
				answer.append(gui.messageBox(
					# Translators: asks whether to continue when Claude Code would bill outside the Claude plan.
					# {names} is a list of environment variable names, don't translate them.
					_("These environment variables are set: {names}. "
						"Claude Code will use them instead of your Claude plan, "
						"which may result in charges to another account. Do you want to continue?").format(
						names=", ".join(names)
					),
					# Translators: the title of the message that warns about possible charges
					_("Possible charges"),
					wx.YES_NO | wx.ICON_WARNING,
				) == wx.YES)
			finally:
				answered.set()

		wx.CallAfter(ask)
		answered.wait()
		return bool(answer and answer[0])

	def confirm_billing(self):
		"""Ask before Claude Code bills outside the Claude plan. Call from a worker thread.
		Raises ReportedError if the user says no."""
		import ui
		billing = {name: os.environ[name] for name in CLAUDE_CLI_BILLING_VARIABLES if os.environ.get(name)}
		billing_hash = hashlib.sha256(json.dumps(billing, sort_keys=True).encode("utf-8")).hexdigest() if billing else ""
		if billing and billing_hash != self.approved_billing_hash:
			with self._approval_lock:
				if billing_hash != self.approved_billing_hash:
					if not self._confirm_billing_variables(list(billing)):
						# Translators: spoken when the user chooses not to continue after the charges warning
						message = _("Request canceled.")
						ui.message(message)
						raise ReportedError(message)
					self.approved_billing_hash = billing_hash
					self.save_config()

	def _run(self, content):
		import tones
		import ui
		self.confirm_billing()
		try:
			executable = claude_cli.find_executable(self.executable_path)
			return claude_cli.run(
				executable, content, self.chosen_model, CLAUDE_CLI_SYSTEM_PROMPT, self.cli_effort, self.timeout
			)
		except claude_cli.ClaudeCLIError as error:
			tones.beep(150, 200)
			ui.message(str(error))
			raise ReportedError(str(error)) from error

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		description = self._run([_claude_image_block(base64_image), {"type": "text", "text": prompt}])
		self.start_conversation(image_path, prompt, description)
		return description

	def _request_conversation(self, messages):
		return self._run(build_claude_cli_content(messages))

	def create_computer_session(self, task):
		import claude_cli_computer
		return claude_cli_computer.ClaudeCodeComputerSession(self, task)


class MistralAI(BaseDescriptionService):
	supported_formats = [".png", ".jpg", ".jpeg", ".webp", ".gif"]
	needs_api_key = True

	def _get_conversation_url(self):
		return "https://api.mistral.ai/v1/chat/completions"

	def _get_conversation_headers(self):
		return {
			"User-Agent": "curl/8.4.0",
			"Content-Type": "application/json",
			"Authorization": "Bearer " + self.api_key,
		}

	def build_conversation_payload(self, messages, **kw):
		"""Override for MistralAI's OpenAI-compatible format with image_url"""
		formatted_messages = []
		for msg in messages:
			if msg["role"] == "user" and msg.get("image"):
				# Message with an image
				formatted_msg = {
					"role": "user",
					"content": [
						{"type": "text", "text": msg["content"]},
						{
							"type": "image_url",
							"image_url": f"data:image/jpeg;base64,{msg['image']}",
						},
					],
				}
			else:
				# Text-only message
				formatted_msg = {"role": msg["role"], "content": msg["content"]}
			formatted_messages.append(formatted_msg)
		payload = {
			"model": self.internal_model_name,
			"messages": formatted_messages,
		}
		effective_max = kw.get("max_tokens", self.max_tokens)
		if effective_max is not None:
			payload["max_tokens"] = effective_max
		return payload

	def _extract_conversation_response(self, response_json):
		content = super()._extract_conversation_response(response_json)
		# Reasoning models reply with a list of chunks: a "thinking" chunk, then the answer as "text" chunks.
		if isinstance(content, list):
			return "".join(chunk.get("text", "") for chunk in content if chunk.get("type") == "text")
		return content

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			import ui

			# Translators: spoken when the model sends back an empty description.
			ui.message(_("The model returned an empty response."))
			return
		self.start_conversation(image_path, prompt, content)
		return content


class MistralLarge4(MistralAI):
	name = "Mistral Large 4"
	description = _(
		# translators: the description for MistralAI's Mistral Large 4 model, as shown in the configuration dialog.
		"Mistral's open-weight multimodal flagship model, with a 1M token context window."
	)
	internal_model_name = "mistral-large-4-0"
	about_url = "https://docs.mistral.ai/models/mistral-large-4-0"


class Grok4Base(BaseGPT):
	openai_url = "https://api.x.ai/v1/chat/completions"
	supported_formats = [
		".jpeg",
		".jpg",
		".png",
	]

	def _get_completion_token_param_name(self):
		# Grok 4 reasoning models require max_completion_tokens
		return "max_completion_tokens"


class Grok4_3(Grok4Base):
	name = "Grok 4.3"
	description = _(
		# translators: the description for the xAI Grok 4.3 model in the model configuration dialog
		"xAI's recommended flagship reasoning model with a 1M token context window. Features always-on chain-of-thought reasoning and support for image input."
	)
	about_url = "https://docs.x.ai/developers/models"
	internal_model_name = "grok-4.3"
	effort_levels = ['none', 'low', 'medium', 'high', 'xhigh']


class Grok4_5(Grok4Base):
	name = "Grok 4.5"
	description = _(
		# translators: the description for the xAI Grok 4.5 model in the model configuration dialog
		"An xAI reasoning model with image input and a 500k token context window. Reasoning is always on."
	)
	about_url = "https://docs.x.ai/developers/models/grok-4.5"
	internal_model_name = "grok-4.5"
	effort_levels = ['low', 'medium', 'high']


class Grok4_6(Grok4Base):
	name = "Grok 4.6"
	description = _(
		# translators: the description for the xAI Grok 4.6 model in the model configuration dialog
		"An xAI reasoning model with image input and a 500k token context window. Reasoning is always on."
	)
	about_url = "https://docs.x.ai/developers/models/grok-4.6"
	internal_model_name = "grok-4.6"
	effort_levels = ['low', 'medium', 'high', 'xhigh']


class Grok4_7(Grok4Base):
	name = "Grok 4.7"
	description = _(
		# translators: the description for the xAI Grok 4.7 model in the model configuration dialog
		"xAI's most capable model, with image input and a 500k token context window. Reasoning is always on."
	)
	about_url = "https://docs.x.ai/developers/models/grok-4.7"
	internal_model_name = "grok-4.7"
	effort_levels = ['low', 'medium', 'high', 'xhigh']


class Grok4_20NonReasoning(Grok4Base):
	name = "Grok 4.20 (non-reasoning)"
	description = _(
		# translators: the description for the xAI Grok 4.20 (non-reasoning) model in the model configuration dialog
		"xAI's fast, low-cost model for instant responses without a reasoning step. Supports image input and a 1M token context window."
	)
	about_url = "https://docs.x.ai/developers/models/grok-4.20-0309-non-reasoning"
	internal_model_name = "grok-4.20-0309-non-reasoning"


class Kimi(BaseGPT):
	openai_url = "https://api.moonshot.ai/v1/chat/completions"
	supported_formats = [
		".gif",
		".jpeg",
		".jpg",
		".png",
		".webp",
	]


class KimiK3(Kimi):
	name = "Kimi K3"
	description = _(
		# translators: the description for Moonshot AI's Kimi K3 model in the model configuration dialog
		"Moonshot AI's flagship multimodal model, with a 1M token context window and strong reasoning across text, image, and video."
	)
	about_url = "https://platform.kimi.ai/docs/guide/use-kimi-vision-model"
	internal_model_name = "kimi-k3"


class KimiK2_6(Kimi):
	name = "Kimi K2.6"
	description = _(
		# translators: the description for Moonshot AI's Kimi K2.6 model in the model configuration dialog
		"A capable Kimi multimodal model that understands both image and video input alongside text."
	)
	about_url = "https://platform.kimi.ai/docs/guide/use-kimi-vision-model"
	internal_model_name = "kimi-k2.6"


class Ollama(BaseDescriptionService):
	name = "Ollama"
	needs_api_key = False
	needs_base_url = True
	description = _(
		# translators: the description for the Ollama model, as shown in the configuration dialog
		"The quickest way to get up and running with large language models."
	)
	supported_formats = [
		".jpeg",
		".jpg",
		".png",
	]
	about_url = "https://github.com/ollama/ollama/blob/main/README.md#quickstart"

	def list_model_names(self, base_url):
		base_url = base_url or self.base_url
		url = urllib.parse.urljoin(base_url, "api/tags")
		try:
			content = urllib.request.urlopen(url=url).read()
		except Exception as exc:
			import ui

			# translators: the message spoken in the Ollama configuration dialog upon pressing "list models", when the base URL cannot be contacted.
			ui.message(_("Could not contact the provided base URL. {error}").format(error=exc))
			return
		content = json.loads(content)
		models = [model["model"] for model in content["models"]]
		return models

	def build_conversation_payload(self, messages, **kw):
		"""Override for Ollama's chat format with images array"""
		formatted_messages = []
		for msg in messages:
			formatted_msg = {"role": msg["role"], "content": msg["content"]}
			if msg.get("image"):
				formatted_msg["images"] = [msg["image"]]
			formatted_messages.append(formatted_msg)
		return {
			"model": self.chosen_model,
			"messages": formatted_messages,
			"stream": False,
		}

	def _get_conversation_url(self):
		return urllib.parse.urljoin(self.base_url, "api/chat")

	def _get_conversation_headers(self):
		return {"Content-Type": "application/json"}

	def _extract_conversation_response(self, response_json):
		if "message" not in response_json:
			import ui

			ui.message(
				_("The response appears to be malformed. {response}").format(response=repr(response_json))
			)
			return ""
		return response_json["message"]["content"]

	@cached_description
	def process(self, image_path, **kw):
		# Build single-image conversation
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		# Use conversation methods for consistency
		payload = self.build_conversation_payload(messages)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			return
		self.start_conversation(image_path, prompt, content)
		return content


class LiteLLMProxy(BaseDescriptionService):
	name = "LiteLLM Proxy"
	needs_api_key = False
	needs_base_url = True
	# translators: the description for the LiteLLM Proxy model, as shown in the configuration dialog
	description = _("Access multiple AI models through a unified LiteLLM proxy server.")
	supported_formats = [
		".gif",
		".jpeg",
		".jpg",
		".png",
		".webp",
	]
	about_url = "https://docs.litellm.ai/docs/proxy/quick_start"

	def list_model_names(self, base_url, api_key=None):
		base_url = base_url or self.base_url
		api_key = api_key or self.api_key
		if not base_url:
			import ui

			# translators: the message spoken in the LiteLLM configuration dialog when no base URL is provided
			ui.message(_("Please provide a base URL first."))
			return

		url = urllib.parse.urljoin(base_url, "v1/models")
		headers = {"Content-Type": "application/json", "User-Agent": "curl/8.4.0"}
		if api_key:
			headers["Authorization"] = f"Bearer {api_key}"

		try:
			request = urllib.request.Request(url, headers=headers)
			content = urllib.request.urlopen(request).read()
		except Exception as exc:
			import ui

			# translators: the message spoken in the LiteLLM configuration dialog upon pressing "list models", when the proxy cannot be contacted.
			ui.message(_("Could not contact the LiteLLM proxy server. {error}").format(error=exc))
			return

		try:
			content = json.loads(content)
			models = [model["id"] for model in content.get("data", [])]
			return models
		except (json.JSONDecodeError, KeyError) as exc:
			import ui

			# translators: the message spoken when the LiteLLM proxy returns an unexpected response format
			ui.message(_("Unexpected response format from LiteLLM proxy. {error}").format(error=exc))
			return

	def build_conversation_payload(self, messages, **kw):
		"""Build OpenAI-compatible payload for LiteLLM proxy"""
		formatted_messages = []
		for msg in messages:
			formatted_msg = {"role": msg["role"], "content": []}

			# Add text content
			if msg.get("content"):
				formatted_msg["content"].append(
					{"type": "text", "text": msg["content"]}
				)

			# Add image content if present
			if msg.get("image"):
				formatted_msg["content"].append(
					{
						"type": "image_url",
						"image_url": {"url": f"data:image/jpeg;base64,{msg['image']}"},
					}
				)

			formatted_messages.append(formatted_msg)

		payload = {"messages": formatted_messages, "stream": False}
		effective_max = kw.get("max_tokens", self.max_tokens)
		if effective_max is not None:
			payload["max_tokens"] = effective_max
		# Add model if specified
		if self.chosen_model:
			payload["model"] = self.chosen_model
		return payload

	def _get_conversation_url(self):
		return urllib.parse.urljoin(self.base_url, "v1/chat/completions")

	def _get_conversation_headers(self):
		headers = {"Content-Type": "application/json", "User-Agent": "curl/8.4.0"}
		if self.api_key:
			headers["Authorization"] = f"Bearer {self.api_key}"
		return headers

	def _extract_conversation_response(self, response_json):
		if (
			"choices" not in response_json
			or not response_json["choices"]
			or "message" not in response_json["choices"][0]
		):
			import ui

			ui.message(
				_("The response appears to be malformed. {response}").format(response=repr(response_json))
			)
			return ""
		return response_json["choices"][0]["message"]["content"]

	@cached_description
	def process(self, image_path, **kw):
		"""Process an image through the LiteLLM proxy and return a description"""
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			return
		self.start_conversation(image_path, prompt, content)
		return content


class LlamaCPP(BaseDescriptionService):
	name = "llama.cpp"
	needs_api_key = False
	needs_base_url = True
	supported_formats = [
		".jpeg",
		".jpg",
		".png",
	]
	description = _(
		# translators: the description for the llama.cpp option in the model configuration dialog
		"""llama.cpp is a state-of-the-art, open-source solution for running large language models locally and in the cloud.
This add-on integration assumes that you have obtained llama.cpp from Github and an image capable model from Huggingface or another repository, and that a server is currently running to handle requests. Though the process for getting this working is largely a task for the user that knows what they are doing, you can find basic steps in the add-on documentation."""
	)

	def build_conversation_payload(self, messages, **kw):
		"""Override for llama.cpp's completion format with image_data"""
		# Build conversation context as a single prompt
		prompt_parts = []
		image_data = []
		image_id = 1
		for msg in messages:
			if msg["role"] == "user":
				if msg.get("image"):
					prompt_parts.append(f"USER: [img-{image_id}]\n{msg['content']}")
					image_data.append({"data": msg["image"], "id": image_id})
					image_id += 1
				else:
					prompt_parts.append(f"USER: {msg['content']}")
			else:
				prompt_parts.append(f"ASSISTANT: {msg['content']}")
		prompt_parts.append("ASSISTANT:")
		payload = {
			"prompt": "\n".join(prompt_parts),
			"stream": False,
			"temperature": 1.0,
		}
		effective_max = kw.get("max_tokens", self.max_tokens)
		if effective_max is not None:
			payload["n_predict"] = effective_max
		if image_data:
			payload["image_data"] = image_data
		return payload

	def _get_conversation_url(self):
		return urllib.parse.urljoin(
			self.base_url or "http://localhost:8080", "completion"
		)

	def _get_conversation_headers(self):
		return {"Content-Type": "application/json"}

	def _extract_conversation_response(self, response_json):
		if "content" not in response_json:
			import ui

			ui.message(
				_(
					"Image recognition response appears to be malformed.\n{response}"
				).format(response=repr(response_json))
			)
			return ""
		return response_json["content"]

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		prompt = kw.get("prompt") or self.prompt
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			return
		self.start_conversation(image_path, prompt, content)
		return content


class VivoBlueLMVision(BaseDescriptionService):
	name = "vivo BlueLM Vision (NVDA-CN)"
	description = _(
		# translators: the description for the vivo BlueLM Vision model, as shown in the configuration dialog.
		"A multimodal model from vivo, accessed via NVDA-CN account. This service is provided by the NVDA Chinese community and requires your nvdacn.com credentials."
	)
	about_url = "https://nvdacn.com/"
	internal_model_name = "BlueLM-Vision-Aid"
	needs_api_key = False
	supported_formats = [".jpeg", ".jpg", ".png", ".webp"]

	# Custom properties to manage NVDA-CN credentials from the config file.
	@property
	def nvdacn_user(self):
		return ch.config[self.name].get("nvdacn_user")

	@nvdacn_user.setter
	def nvdacn_user(self, value):
		ch.config[self.name]["nvdacn_user"] = value

	@property
	def nvdacn_pass(self):
		return ch.config[self.name].get("nvdacn_pass")

	@nvdacn_pass.setter
	def nvdacn_pass(self, value):
		ch.config[self.name]["nvdacn_pass"] = value

	@property
	def is_available(self):
		"""Determines if the service is ready based on the presence of both user credentials."""
		return bool(self.nvdacn_user and self.nvdacn_pass)

	def build_conversation_payload(self, messages, **kw):
		"""
		Translates the addon's internal message format to the specific format required by the VIVO API.
		The VIVO API requires image and text to be sent as separate, consecutive user messages.
		"""
		vivo_messages = []
		for msg in messages:
			if msg["role"] == "user":
				if msg.get("image"):
					media_type = detect_image_media_type(msg["image"])
					vivo_messages.append(
						{
							"role": "user",
							"content": f"data:{media_type};base64,{msg['image']}",
							"contentType": "image",
						}
					)
				vivo_messages.append(
					{"role": "user", "content": msg["content"], "contentType": "text"}
				)
			else:  # Assistant messages are straightforward.
				vivo_messages.append(
					{
						"role": "assistant",
						"content": msg["content"],
						"contentType": "text",
					}
				)
		extra = {"enable_thinking": False}
		effective_max = kw.get("max_tokens", self.max_tokens)
		if effective_max is not None:
			extra["max_tokens"] = effective_max
		return {
			"model": self.internal_model_name,
			"sessionId": str(uuid.uuid4()),
			"messages": vivo_messages,
			"provider": "vivo",
			"extra": extra,
		}

	def _extract_conversation_response(self, response_json):
		"""
		Extracts content from a successful response or raises an exception for business errors.
		This approach prevents caching of failed API calls.
		"""
		import ui

		if not isinstance(response_json, dict):
			raise ValueError(
				# Translators: spoken when the vivo API sends back a response that cannot be read.
				# {response} is the raw response.
				_("The response appears to be malformed. {response}").format(response=repr(response_json))
			)
		if response_json.get("code") != 0:
			error_msg = response_json.get("msg", "Unknown error from vivo API")
			log.warning(
				f"VIVO API returned a business error. Code: {response_json.get('code')}, Message: {error_msg}"
			)
			formatted_error = _("API Error: {error}").format(error=error_msg)
			ui.message(formatted_error)
			raise IOError(formatted_error)
		data_obj = response_json.get("data", {})
		if not isinstance(data_obj, dict):
			data_obj = {}
		content = (
			data_obj.get("content")
			or data_obj.get("message")
			or data_obj.get("reply")
			or response_json.get("content")
			or ""
		)
		inner_data = content
		if isinstance(content, str):
			try:
				inner_data = json.loads(content)
			except json.JSONDecodeError:
				pass
			if isinstance(inner_data, str):
				content = inner_data
		if isinstance(inner_data, list) and all(
			isinstance(item, dict) and isinstance(item.get("text"), str)
			for item in inner_data
		):
			content = "".join(item["text"] for item in inner_data)
		if not isinstance(content, str):
			content = json.dumps(content, ensure_ascii=False)
		if not content.strip():
			# Translators: spoken when the model sends back an empty description.
			raise ValueError(_("The model returned an empty response."))
		return content

	def _perform_vivo_request(self, messages, **kw):
		"""
		A centralized helper to handle the VIVO request lifecycle.
		It catches specific, un-messaged errors to provide feedback,
		while letting already-messaged errors from post() propagate.
		"""
		try:
			request_id = str(uuid.uuid4())
			uri = "/vivogpt/completions"
			params = {"requestId": request_id}
			log.debug(f"Preparing VIVO request with ID: {request_id}")
			# This is the only place that might raise an error without a prior ui.message() call.
			headers = vivo_auth.gen_sign_headers(
				self.nvdacn_user, self.nvdacn_pass, "POST", uri, params
			)
			headers["Content-Type"] = "application/json"
			payload = self.build_conversation_payload(messages, **kw)
			full_url = (
				f"https://api-ai.vivo.com.cn{uri}?{urllib.parse.urlencode(params)}"
			)
			log.info(
				f"Sending request to VIVO API endpoint for request ID: {request_id}"
			)
			# The global post() function handles its own UI messaging for network errors and will raise IOError.
			response_bytes = post(
				url=full_url,
				headers=headers,
				data=json.dumps(payload).encode("utf-8"),
				timeout=self.timeout,
			)
			if not response_bytes:
				# This case is a safeguard; post() should raise an exception on failure.
				raise IOError(_("Network request failed unexpectedly."))
			response_json = json.loads(response_bytes.decode("utf-8"))
			# This method also handles its own UI messaging and will raise IOError on VIVO business errors.
			return self._extract_conversation_response(response_json)
		except (ValueError, ConnectionError, json.JSONDecodeError) as e:
			# This includes auth errors from vivo_auth, or malformed JSON responses.
			import ui

			log.error(
				f"An error occurred during VIVO request preparation or parsing: {e}",
				exc_info=True,
			)
			ui.message(str(e))
			# Re-throw the exception to ensure the operation fails correctly.
			raise

	@cached_description
	def process(self, image_path, **kw):
		"""
		Handles the initial image description request.
		It is wrapped by @cached_description, so any exception thrown will prevent
		the failed result from being cached.
		"""
		prompt = kw.get("prompt") or self.prompt
		messages = [
			{"role": "user", "content": prompt, "image": encode_image(image_path)}
		]
		content = self._perform_vivo_request(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		self.start_conversation(image_path, prompt, content)
		return content

	def add_to_conversation(
		self, user_message, image_path=None, include_original_image=True
	):
		"""
		Handles follow-up questions in a multimodal conversation.
		"""
		import ui

		if not self.has_conversation():
			error_msg = _("No active conversation. Please describe an image first.")
			ui.message(error_msg)
			return error_msg
		messages = self._conversations[self._active_conversation].copy()
		new_message = {"role": "user", "content": user_message}
		if image_path:
			new_message["image"] = encode_image(image_path)
		messages.append(new_message)
		try:
			ai_response = self._perform_vivo_request(messages)
			messages.append({"role": "assistant", "content": ai_response})
			self._conversations[self._active_conversation] = messages
			return ai_response
		except Exception as e:
			# The user has already heard the specific error, so we just return the string
			# for display in the dialog's history. No new ui.message() is needed here.
			return str(e)


class Seer(BaseDescriptionService):
	name = "Seer"
	needs_api_key = False
	needs_base_url = True
	description = _(
		# translators: description of the Seer local vision provider
		"Private, on-device image descriptions using PaliGemma2. "
		"No API key or cloud connection required. "
		"Note: this is a captioning model, prompts and follow-up questions are not supported. "
		"Install the Seer daemon to get started."
	)
	about_url = "https://github.com/recursia-lab/Seer"
	supported_formats = [".jpeg", ".jpg", ".png", ".webp", ".bmp"]

	@cached_description
	def process(self, image_path, **kw):
		base64_image = encode_image(image_path)
		payload = json.dumps(
			{
				"image_b64": base64_image,
				"task": "caption",
			}
		).encode("utf-8")
		headers = {"Content-Type": "application/json"}
		url = urllib.parse.urljoin(self.base_url.rstrip("/") + "/", "describe")
		response = post(url=url, headers=headers, data=payload, timeout=self.timeout)
		if not response:
			return None
		resp_json = json.loads(response.decode("utf-8"))
		content = resp_json.get("description", "").strip()
		if not content:
			return None
		return content

	def add_to_conversation(
		self, user_message, image_path=None, include_original_image=True
	):
		# PaliGemma2 is a captioner, not a conversational model
		return _(
			"Seer uses PaliGemma2 which describes images but does not support follow-up questions."
		)


def encode_multipart_formdata(fields, files):
	boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
	body = bytearray()
	for key, value in fields.items():
		if value is None:
			continue
		body.extend(f"--{boundary}\r\n".encode("utf-8"))
		body.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
		body.extend(f"{value}\r\n".encode("utf-8"))
	for key, (filename, file_bytes, content_type) in files.items():
		body.extend(f"--{boundary}\r\n".encode("utf-8"))
		body.extend(
			f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'.encode("utf-8")
		)
		body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
		body.extend(file_bytes)
		body.extend(b"\r\n")
	body.extend(f"--{boundary}--\r\n".encode("utf-8"))
	content_type_header = f"multipart/form-data; boundary={boundary}"
	return bytes(body), content_type_header


class DatalabChandra2(BaseDescriptionService):
	name = "Datalab Chandra 2"
	description = _(
		# translators: description of the Datalab Chandra 2 vision model
		"Datalab Chandra 2 is a state-of-the-art vision and OCR model specialized in complex document layouts, "
		"tables, forms, handwriting, charts, and math. Supports Datalab's Cloud / On-Prem API as well as "
		"self-hosted OpenAI-compatible vLLM endpoints."
	)
	about_url = "https://github.com/datalab-to/chandra"
	DEFAULT_PROMPT = (
		"Extract and transcribe all text, tables, forms, math formulas, and layout from this image in markdown format. "
		"Describe any visual elements or diagrams."
	)
	needs_api_key = True
	needs_base_url = True
	supported_formats = [".jpeg", ".jpg", ".png", ".webp"]
	MAX_POLL_FAILURES = 3

	@property
	def mode(self):
		return ch.config[self.name].get("mode", "balanced")

	@mode.setter
	def mode(self, value):
		ch.config[self.name]["mode"] = value

	@property
	def internal_model_name(self):
		return self.chosen_model or "datalab-to/chandra-ocr-2"

	def is_convert_api(self, base_url=None):
		if base_url is None:
			base_url = self.base_url
		url = (base_url or "").strip().lower()
		return (
			not url
			or "datalab.to" in url
			or url.endswith("/convert")
			or "/api/v1/convert" in url
		)

	@property
	def is_available(self):
		url = (self.base_url or "").strip().lower()
		if not url or "datalab.to" in url:
			return bool(self.api_key)
		return True

	def _get_conversation_url(self):
		base = (self.base_url or "http://localhost:8000/v1").rstrip("/")
		if base.endswith("/chat/completions"):
			return base
		return f"{base}/chat/completions"

	def _get_conversation_headers(self):
		headers = {"Content-Type": "application/json"}
		if self.api_key:
			headers["Authorization"] = f"Bearer {self.api_key}"
		return headers

	def _report_convert_error(self, message):
		import ui
		import wx

		wx.CallAfter(ui.message, message)

	def _build_upload_file(self, image_path):
		filename = os.path.basename(image_path)
		ext = os.path.splitext(filename)[1].lower()
		if ext in (".jpg", ".jpeg"):
			mime_type = "image/jpeg"
		elif ext == ".png":
			mime_type = "image/png"
		elif ext == ".webp":
			mime_type = "image/webp"
		else:
			mime_type = "image/png"
			if not filename.endswith(".png"):
				filename += ".png"

		with open(image_path, "rb") as f:
			file_bytes = f.read()
		return filename, file_bytes, mime_type

	def _submit_convert_request(self, image_path, convert_url, api_key, timeout_val, mode_val):
		fields = {
			"output_format": "markdown",
			"mode": mode_val,
			"paginate": "false",
		}
		files = {
			"file": self._build_upload_file(image_path),
		}
		data_bytes, content_type_header = encode_multipart_formdata(fields, files)

		headers = {
			"Content-Type": content_type_header,
			"User-Agent": "NVDA-AIContentDescriber/1.0",
		}
		if api_key:
			headers["X-API-Key"] = api_key

		try:
			initial_response = post(
				url=convert_url,
				headers=headers,
				data=data_bytes,
				timeout=min(timeout_val, 30),
				quiet=True,
			)
		except Exception as e:
			log.exception("Error calling Datalab conversion API")
			# translators: message spoken when an error occurs while contacting the Datalab API
			self._report_convert_error(_("Datalab API error: {error}").format(error=str(e)))
			return None

		if not initial_response:
			return None

		try:
			initial_json = json.loads(initial_response.decode("utf-8"))
		except json.JSONDecodeError:
			# translators: message spoken when the Datalab API returns an invalid or non-JSON response
			self._report_convert_error(_("Invalid response received from Datalab API."))
			return None

		if not initial_json.get("success", True) or initial_json.get("error"):
			# translators: message spoken when a Datalab conversion request fails
			err = initial_json.get("error") or _("Datalab conversion request failed.")
			self._report_convert_error(str(err))
			return None
		return initial_json

	def _get_request_check_url(self, initial_json, convert_url):
		request_check_url = initial_json.get("request_check_url")
		if not request_check_url:
			request_id = initial_json.get("request_id")
			if not request_id:
				# translators: message spoken when Datalab does not return a request check URL
				self._report_convert_error(_("No request check URL returned by Datalab."))
				return None
			base = convert_url.split("/api/v1/convert")[0] or "https://www.datalab.to"
			request_check_url = f"{base}/api/v1/convert/{request_id}"
		return urllib.parse.urljoin(convert_url, request_check_url)

	def _extract_convert_result(self, check_json):
		if check_json.get("success") is False or (check_json.get("error") and not check_json.get("markdown")):
			# translators: message spoken when Datalab Chandra 2 conversion fails
			err_msg = check_json.get("error") or _("Datalab Chandra 2 conversion failed.")
			self._report_convert_error(str(err_msg))
			return None

		markdown = check_json.get("markdown")
		if markdown is None and "result" in check_json and isinstance(check_json["result"], dict):
			markdown = check_json["result"].get("markdown")
		if not markdown:
			markdown = check_json.get("html") or check_json.get("text") or ""
		if not markdown and check_json.get("result_url"):
			result_url = check_json["result_url"]
			try:
				with urllib.request.urlopen(result_url, timeout=15) as r_resp:
					r_json = json.loads(r_resp.read().decode("utf-8"))
					markdown = r_json.get("markdown", "")
			except Exception as e:
				log.debug(f"Failed fetching result_url: {e}")
		if markdown:
			return markdown
		# translators: message spoken when Datalab Chandra 2 returns an empty response
		self._report_convert_error(_("No content returned from Datalab Chandra 2."))
		return None

	def _poll_convert_result(self, request_check_url, api_key, timeout_val):
		check_headers = {
			"User-Agent": "NVDA-AIContentDescriber/1.0",
		}
		if api_key:
			check_headers["X-API-Key"] = api_key

		start_time = time.time()
		failures = 0
		while time.time() - start_time < timeout_val:
			time.sleep(1)
			req = urllib.request.Request(request_check_url, headers=check_headers, method="GET")
			try:
				with urllib.request.urlopen(req, timeout=10) as resp:
					resp_bytes = resp.read()
			except urllib.error.HTTPError as e:
				if e.code == 429 or e.code >= 500:
					log.debug(f"Retryable polling error from Datalab: {e}")
					continue
				log.error(f"Datalab polling failed: {e}")
				# translators: message spoken when checking the status of a Datalab conversion fails
				self._report_convert_error(_("Datalab API error: {error}").format(error=str(e)))
				return None
			except Exception as e:
				failures += 1
				log.debug(f"Polling error from Datalab: {e}")
				if failures >= self.MAX_POLL_FAILURES:
					# translators: message spoken when checking the status of a Datalab conversion fails
					self._report_convert_error(_("Datalab API error: {error}").format(error=str(e)))
					return None
				continue
			failures = 0

			try:
				check_json = json.loads(resp_bytes.decode("utf-8"))
			except json.JSONDecodeError:
				continue

			status = str(check_json.get("status", "")).lower()
			if status == "complete":
				return self._extract_convert_result(check_json)
			elif status in ("failed", "error"):
				# translators: message spoken when Datalab Chandra 2 conversion fails
				err_msg = check_json.get("error") or _("Datalab Chandra 2 conversion failed.")
				self._report_convert_error(str(err_msg))
				return None

		# translators: message spoken when Datalab Chandra 2 conversion times out
		self._report_convert_error(_("Datalab Chandra 2 conversion timed out."))
		return None

	def _process_convert_api(self, image_path, **kw):
		mode_val = kw.get("mode") or self.mode
		if mode_val not in ("fast", "balanced", "accurate"):
			mode_val = "balanced"
		convert_url = (kw.get("base_url") or self.base_url or "").strip()
		if not convert_url:
			convert_url = "https://www.datalab.to/api/v1/convert"
		api_key = kw.get("api_key") or self.api_key
		timeout_val = int(kw.get("timeout") or self.timeout or 100)

		initial_json = self._submit_convert_request(image_path, convert_url, api_key, timeout_val, mode_val)
		if initial_json is None:
			return None
		if not initial_json.get("request_check_url") and initial_json.get("markdown"):
			return initial_json["markdown"]
		request_check_url = self._get_request_check_url(initial_json, convert_url)
		if not request_check_url:
			return None
		return self._poll_convert_result(request_check_url, api_key, timeout_val)

	def _process_openai_api(self, image_path, **kw):
		prompt = kw.get("prompt") or self.prompt
		base64_image = encode_image(image_path)
		messages = [{"role": "user", "content": prompt, "image": base64_image}]
		payload = self.build_conversation_payload(
			messages, max_tokens=kw.get("max_tokens", self.max_tokens)
		)
		headers = self._get_conversation_headers()
		url = self._get_conversation_url()
		response = post(
			url=url,
			headers=headers,
			data=json.dumps(payload).encode("utf-8"),
			timeout=self.timeout,
		)
		if not response:
			return None
		response_json = json.loads(response.decode("utf-8"))
		content = self._extract_conversation_response(response_json)
		if not content:
			return None
		self.start_conversation(image_path, prompt, content)
		return content

	@cached_description
	def process(self, image_path, **kw):
		if self.is_convert_api():
			return self._process_convert_api(image_path, **kw)
		return self._process_openai_api(image_path, **kw)

	def add_to_conversation(
		self, user_message, image_path=None, include_original_image=True
	):
		if self.is_convert_api():
			# translators: message spoken when a user attempts a follow-up question on Datalab Convert API
			raise ValueError(_(
				"Datalab Chandra 2 Convert API is specialized for OCR and document transcription, "
				"and does not support follow-up questions."
			))
		return super().add_to_conversation(
			user_message, image_path=image_path, include_original_image=include_original_image
		)

	def has_conversation(self):
		return not self.is_convert_api() and super().has_conversation()


models = [
	# Free
	OpenRouter(),
	# Claude Code login
	ClaudeCodeCLI(),
	# OpenAI
	GPT54(),
	GPT54Mini(),
	GPT55(),
	GPT55Pro(),
	GPT6Astra(),
	GPT6Luna(),
	GPT61Sol(),
	GPT61Terra(),
	# Anthropic
	Claude5_5Haiku(),
	Claude4_5Sonnet(),
	Claude4_6Sonnet(),
	Claude5Sonnet(),
	Claude5_5Sonnet(),
	Claude4_5Opus(),
	Claude4_6Opus(),
	Claude4_7Opus(),
	Claude4_8Opus(),
	Claude5Opus(),
	Claude5_5Opus(),
	Claude5Fable(),
	Claude5_1Fable(),
	Claude5_2Fable(),
	# Google
	Gemini2_5Flash(),
	Gemini2_5FlashLite(),
	Gemini2_5Pro(),
	Gemini3_1FlashLite(),
	Gemini3_1ProPreview(),
	Gemini3_5Flash(),
	Gemini3_5FlashLite(),
	Gemini3_6Flash(),
	Gemini3_7Flash(),
	Gemini3_8Flash(),
	Gemini4Hydrogen(),
	Gemini4Argon(),
	Gemini4Carbon(),
	# xAI
	Grok4_20NonReasoning(),
	Grok4_3(),
	Grok4_5(),
	Grok4_6(),
	Grok4_7(),
	# Mistral
	MistralLarge4(),
	# Moonshot AI (Kimi)
	KimiK2_6(),
	KimiK3(),
	# vivo (NVDA-CN)
	VivoBlueLMVision(),
	# Datalab
	DatalabChandra2(),
	# Local / self-hosted
	Ollama(),
	Seer(),
	LlamaCPP(),
	LiteLLMProxy(),
]


def list_available_models():
	return [model for model in models if model.is_available or model.always_listed]


def list_available_model_names():
	return [model.name for model in list_available_models()]


def get_model_by_name(model_name):
	model_name = model_name.lower()
	for model in models:
		if model.name.lower() == model_name:
			return model
