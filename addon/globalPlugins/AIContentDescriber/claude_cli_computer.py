# Computer control through the user's installed Claude Code for the AI Content Describer NVDA add-on
# Copyright (C) 2023 - 2026, Carter Temm
# This add-on is free software, licensed under the terms of the GNU General Public License (version 2).
# For more details see: https://www.gnu.org/licenses/gpl-2.0.html

import collections
import itertools
import json
import queue
import shutil
import threading

import addonHandler
import logHandler

import claude_cli
import mcp_bridge
from computer_use import ACTION_OK, SYSTEM_PROMPT, format_focus_context
from description_service import StepResult

log = logHandler.log

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	log.warning("Couldn't initialise translations. Is this addon running from NVDA's scratchpad directory?")

# The model reads these texts. They must stay in English.
COMPUTER_SYSTEM_PROMPT = SYSTEM_PROMPT + (
	"\n\nUse the computer tool for every action. When you're sure what each step will do, send "
	"several actions in one call. Each call returns a screenshot taken after its actions."
)
PAUSED_TEXT = (
	"Not run: the user paused computer control before this call ran, and the screen may have changed. "
	"Continue the task. Choose your next actions from this screenshot."
)
FOLLOW_UP_TEXT = (
	"The user sent a new message. Don't call the computer tool now. "
	"End your turn. The user's message comes next."
)
NOT_RUN_FOLLOW_UP_TEXT = "Not run. " + FOLLOW_UP_TEXT
STDERR_LINES_KEPT = 50


def _user_content(texts, screenshot_b64):
	"""Build the content blocks of a stream-json user message from the non-empty texts and an optional screenshot."""
	content = [{"type": "text", "text": text} for text in texts if text]
	if screenshot_b64:
		content.append(
			{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": screenshot_b64}}
		)
	return content


class ClaudeCodeComputerSession:
	"""Computer use through one Claude Code process. The add-on answers its computer tool calls."""

	def __init__(self, service, task):
		self._service = service
		self._task = task
		self._lock = threading.Lock()
		self._generations = itertools.count(1)
		self._generation = 0
		self._events = queue.Queue()
		self._stderr = collections.deque(maxlen=STDERR_LINES_KEPT)
		self._bridge = None
		self._process = None
		self._work_dir = None
		self._pending_call = None
		self._call_count = 0
		self._delivered = False
		self._outcome = None
		self._carry_text = None
		self._interrupt_message = None
		self._sent_injected = None
		self._closed = False
		self._start_lock = threading.Lock()

	def step(self, screenshot_b64, capture_w, capture_h, tool_results, injected_text, focus=None):
		generation = next(self._generations)
		self._generation = generation
		with self._lock:
			if generation != self._generation:
				# The loop abandoned this call and discards its result. Returning None needs no user-visible error text.
				return None
			try:
				if not self._delivered:
					self._deliver(screenshot_b64, tool_results, injected_text, focus)
					self._delivered = True
					self._outcome = self._read_outcome()
				elif isinstance(self._outcome, StepResult) and self._outcome.actions:
					self._replace_stale_call(screenshot_b64, injected_text, focus)
				elif injected_text:
					self._carry_text = self._new_user_text(injected_text)
			except Exception as error:
				self._outcome = error
			outcome = self._outcome
		if isinstance(outcome, Exception):
			raise outcome
		return outcome

	def save(self, step_result):
		with self._lock:
			self._delivered = False
			self._outcome = None
			self._sent_injected = None

	def close(self):
		with self._start_lock:
			self._closed = True
			process = self._process
			bridge = self._bridge
		if process is not None and process.poll() is None:
			claude_cli.kill_tree(process)
		if bridge is not None:
			bridge.close()
		if self._work_dir is not None:
			shutil.rmtree(self._work_dir, ignore_errors=True)

	def _join_user_text(self, injected_text):
		"""Return the carried follow-up text joined with injected_text, and clear the carried text."""
		text = " ".join(t for t in (self._carry_text, injected_text) if t)
		self._carry_text = None
		return text

	def _new_user_text(self, injected_text):
		"""Return the carried text and the part of injected_text that an abandoned step did not send yet.
		A retry after a pause passes the earlier injected text again, followed by the new text."""
		new_text = injected_text
		sent = self._sent_injected
		if injected_text and sent and injected_text.startswith(sent):
			new_text = injected_text[len(sent):].strip()
		if injected_text:
			self._sent_injected = injected_text
		return self._join_user_text(new_text)

	def _deliver(self, screenshot_b64, tool_results, injected_text, focus):
		self._raise_if_closed()
		user_text = self._join_user_text(injected_text)
		self._sent_injected = injected_text
		focus_text = format_focus_context(focus) if focus else ""
		if self._process is None:
			self._start()
			self._write_user_message(_user_content([self._task, user_text, focus_text], screenshot_b64))
		elif self._pending_call is not None:
			failed = any(r.get("status", ACTION_OK) != ACTION_OK for r in tool_results or [])
			lines = [r["compact_result"] for r in tool_results or []]
			self._answer_call(lines, focus_text, screenshot_b64, failed, user_text)
		else:
			self._write_user_message(_user_content([user_text, focus_text], screenshot_b64))

	def _replace_stale_call(self, screenshot_b64, injected_text, focus):
		"""Answer the stored tool call without running it, because the model chose it from the
		screenshot taken before a pause. Then read the outcome the model gives for the new screenshot."""
		focus_text = format_focus_context(focus) if focus else ""
		self._answer_call([PAUSED_TEXT], focus_text, screenshot_b64, True, self._new_user_text(injected_text))
		self._outcome = self._read_outcome()

	def _answer_call(self, lines, focus_text, screenshot_b64, is_error, user_text):
		"""Answer the waiting tool call. With user_text, also tell the model to end its turn, and
		send user_text as a user message after it does."""
		if user_text:
			lines = lines + [FOLLOW_UP_TEXT]
			self._interrupt_message = _user_content([user_text], None)
		text = "\n".join(line for line in lines + [focus_text] if line)
		self._pending_call.answer(text, screenshot_b64, is_error)
		self._pending_call = None

	def _raise_if_closed(self):
		if self._closed:
			# Translators: shown when computer control is used after its session has ended
			raise claude_cli.ClaudeCLIError(_("Computer control has ended."))

	def _start(self):
		self._service.confirm_billing()
		executable = claude_cli.find_executable(self._service.executable_path)
		with self._start_lock:
			self._raise_if_closed()
			self._bridge = mcp_bridge.Bridge(lambda call: self._events.put(("call", call)))
			try:
				self._process, self._work_dir = claude_cli.start_computer_process(
					executable,
					self._service.chosen_model,
					COMPUTER_SYSTEM_PROMPT,
					self._service.cli_effort,
					self._bridge.mcp_config(),
					mcp_bridge.QUALIFIED_TOOL_NAME,
				)
			except claude_cli.ClaudeCLIError:
				self._bridge.close()
				raise
		threading.Thread(target=self._read_stdout, daemon=True).start()
		threading.Thread(target=self._read_stderr, daemon=True).start()

	def _write_user_message(self, content):
		line = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
		try:
			self._process.stdin.write(line.encode("utf-8"))
			self._process.stdin.flush()
		except OSError:
			log.debug("Couldn't write to Claude Code", exc_info=True)
			# No cause: the computer control loop retries errors caused by an OSError as network errors.
			raise claude_cli.ClaudeCLIError(self._stopped_message()) from None

	def _read_outcome(self):
		text_parts = []
		while True:
			try:
				kind, value = self._events.get(timeout=self._service.timeout)
			except queue.Empty:
				raise claude_cli.ClaudeCLIError(
					# Translators: spoken when Claude Code doesn't answer in time. {seconds} is the timeout setting.
					_("Claude Code didn't respond within {seconds} seconds. "
						"Try again, or increase the timeout in the settings.").format(seconds=self._service.timeout)
				)
			if kind == "text":
				text_parts.append(value)
			elif kind == "call" and self._interrupt_message is not None:
				value.answer(NOT_RUN_FOLLOW_UP_TEXT, is_error=True)
			elif kind == "call":
				self._pending_call = value
				self._call_count += 1
				call_id = f"call{self._call_count}"
				actions = [dict(action, call_id=call_id) for action in value.actions]
				return StepResult("\n".join(text_parts), actions, False, None)
			elif kind == "result":
				event, api_error = value
				if event.get("is_error"):
					raise claude_cli.ClaudeCLIError(self._result_error(event, api_error))
				if self._interrupt_message is not None:
					message, self._interrupt_message = self._interrupt_message, None
					self._write_user_message(message)
					continue
				return StepResult("\n".join(text_parts), [], True, None)
			elif kind == "exit":
				raise claude_cli.ClaudeCLIError(self._stopped_message())
			# Any other kind is activity. Reaching the end of the loop restarts the timeout.

	def _read_stdout(self):
		api_error = None
		for line in self._process.stdout:
			try:
				event = json.loads(line)
			except ValueError:
				continue
			if not isinstance(event, dict):
				continue
			self._events.put(("activity", None))
			if event.get("type") == "assistant" and event.get("is_api_error_message"):
				api_error = event
			elif event.get("type") == "assistant":
				for block in (event.get("message") or {}).get("content") or []:
					if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
						self._events.put(("text", block["text"]))
			elif event.get("type") == "result":
				self._events.put(("result", (event, api_error)))
				api_error = None
		self._events.put(("exit", None))

	def _read_stderr(self):
		for line in self._process.stderr:
			self._stderr.append(line.decode("utf-8", "replace"))

	def _result_error(self, event, api_error):
		if api_error is not None:
			return claude_cli.describe_api_error(api_error)
		detail = event.get("result") if isinstance(event.get("result"), str) else ""
		detail = (detail or str(event.get("subtype") or "")).strip()[:claude_cli.MAX_ERROR_DETAIL_CHARS]
		# Translators: spoken when Claude Code reports an error. {error} is Claude Code's English message.
		return _("Claude Code reported an error: {error}").format(error=detail)

	def _stopped_message(self):
		stderr = "".join(self._stderr)
		if claude_cli.UNKNOWN_OPTION_TEXT in stderr:
			# Translators: spoken when the installed Claude Code is too old. "claude update" is a command, don't translate it.
			return _("This version of Claude Code is too old. Open a terminal, run claude update, and try again.")
		code = self._process.poll() if self._process is not None else None
		detail = stderr.strip()[-claude_cli.MAX_ERROR_DETAIL_CHARS:]
		if detail:
			# Translators: spoken when Claude Code reports an error. {error} is Claude Code's English message.
			return _("Claude Code reported an error: {error}").format(error=detail)
		# Translators: spoken when Claude Code stops without a message. {code} is its exit code.
		return _("Claude Code stopped with exit code {code} and gave no details. Try again.").format(code=code)
