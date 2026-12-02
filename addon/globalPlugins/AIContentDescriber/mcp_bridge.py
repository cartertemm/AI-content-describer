# MCP server that lets Claude Code request computer actions from the AI Content Describer NVDA add-on
# Copyright (C) 2023 - 2026, Carter Temm
# This add-on is free software, licensed under the terms of the GNU General Public License (version 2).
# For more details see: https://www.gnu.org/licenses/gpl-2.0.html

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVER_NAME = "aicd"
TOOL_NAME = "computer"
QUALIFIED_TOOL_NAME = f"mcp__{SERVER_NAME}__{TOOL_NAME}"
LOOPBACK_HOST = "127.0.0.1"
DEFAULT_PROTOCOL_VERSION = "2025-06-18"
JSONRPC_METHOD_NOT_FOUND = -32601
POINT_ACTIONS = ("left_click", "right_click", "middle_click", "double_click", "triple_click", "move")
ACTION_TYPES = POINT_ACTIONS + ("left_click_drag", "scroll", "key", "type", "wait", "screenshot")
POINT = ("x", "y")
DRAG = ("startX", "startY", "endX", "endY")
COORDINATE_GROUPS = (POINT, DRAG)
REQUIRED_COORDINATES = {**{name: POINT for name in POINT_ACTIONS}, "left_click_drag": DRAG}
POSITIVE_INTEGERS = ("repeat", "amount")
SCROLL_DIRECTIONS = ("up", "down", "left", "right")
MAX_WAIT_SECONDS = 30
# The model reads these texts. They must stay in English.
SESSION_ENDED_TEXT = "Computer control has ended. Don't call the computer tool again."
TOOL_DESCRIPTION = (
	"Controls the focused window on the user's Windows computer. Runs the actions in order, then "
	"returns a screenshot of the window. Coordinates are pixels from the top-left of the latest "
	"screenshot. Send several actions in one call when you're sure what each one will do. Send an "
	"empty list to only take a screenshot."
)
INTEGER = {"type": "integer"}
TOOL = {
	"name": TOOL_NAME,
	"description": TOOL_DESCRIPTION,
	"inputSchema": {
		"type": "object",
		"properties": {
			"actions": {
				"type": "array",
				"items": {
					"type": "object",
					"properties": {
						"type": {"type": "string", "enum": list(ACTION_TYPES)},
						"x": INTEGER,
						"y": INTEGER,
						"startX": INTEGER,
						"startY": INTEGER,
						"endX": INTEGER,
						"endY": INTEGER,
						"text": {"type": "string", "description": "The text to type."},
						"key": {"type": "string", "description": "A key or key combination, such as enter or ctrl+s."},
						"repeat": {"type": "integer", "minimum": 1},
						"direction": {"type": "string", "enum": list(SCROLL_DIRECTIONS)},
						"amount": {"type": "integer", "minimum": 1},
						"duration": {"type": "number", "minimum": 0, "maximum": MAX_WAIT_SECONDS},
						"hold_keys": {
							"type": "array",
							"items": {"type": "string"},
							"description": "Modifier keys held during a click, drag, or scroll, such as ctrl or shift.",
						},
					},
					"required": ["type"],
				},
			},
		},
		"required": ["actions"],
	},
}


def _is_integer(value):
	return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
	return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_actions(actions):
	"""Return a message that tells the model what is wrong, or None if every action is valid."""
	if not isinstance(actions, list):
		return "actions must be a list."
	for index, action in enumerate(actions, 1):
		kind = action.get("type") if isinstance(action, dict) else None
		if kind not in ACTION_TYPES:
			return f"Action {index}: type must be one of: {', '.join(ACTION_TYPES)}."
		# The loop scales any coordinates it finds, on every action type, before the runner's error
		# handling. A partial or non-integer group would stop the loop thread.
		for group in COORDINATE_GROUPS:
			if group == REQUIRED_COORDINATES.get(kind) or any(name in action for name in group):
				missing = [name for name in group if not _is_integer(action.get(name))]
				if missing:
					return f"Action {index} ({kind}) needs integer {', '.join(missing)}."
		for name in POSITIVE_INTEGERS:
			if name in action and not (_is_integer(action[name]) and action[name] >= 1):
				return f"Action {index} ({kind}): {name} must be a whole number of 1 or more."
		if kind == "key" and not (isinstance(action.get("key"), str) and action["key"].strip()):
			return f"Action {index} (key) needs a key, such as enter or ctrl+s."
		if kind == "type" and not (isinstance(action.get("text"), str) and action["text"]):
			return f"Action {index} (type) needs text."
		if kind == "scroll" and action.get("direction", "down") not in SCROLL_DIRECTIONS:
			return f"Action {index} (scroll): direction must be one of: {', '.join(SCROLL_DIRECTIONS)}."
		duration = action.get("duration", 0)
		if kind == "wait" and not (_is_number(duration) and 0 <= duration <= MAX_WAIT_SECONDS):
			return f"Action {index} (wait) needs a duration from 0 to {MAX_WAIT_SECONDS} seconds."
		hold_keys = action.get("hold_keys", [])
		if not (isinstance(hold_keys, list) and all(isinstance(key, str) for key in hold_keys)):
			return f"Action {index} ({kind}): hold_keys must be a list of key names."
	return None


def tool_result(text, screenshot_b64=None, is_error=False):
	content = [{"type": "text", "text": text}]
	if screenshot_b64:
		content.append({"type": "image", "data": screenshot_b64, "mimeType": "image/png"})
	return {"content": content, "isError": is_error}


class ToolCall:
	"""One computer tool call from Claude Code. Its HTTP thread waits until the add-on answers it."""

	def __init__(self, actions):
		self.actions = actions
		self._answered = threading.Event()
		self._result = None

	def answer(self, text, screenshot_b64=None, is_error=False):
		if self._answered.is_set():
			return
		self._result = tool_result(text, screenshot_b64, is_error)
		self._answered.set()

	def wait(self):
		self._answered.wait()
		return self._result


class Bridge:
	"""An MCP server on the loopback address. Only requests with its random token are served."""

	def __init__(self, on_tool_call):
		self._on_tool_call = on_tool_call
		self._token = secrets.token_hex(32)
		self._lock = threading.Lock()
		self._pending = set()
		self._closed = False
		self._server = ThreadingHTTPServer((LOOPBACK_HOST, 0), _make_handler(self))
		self._server.daemon_threads = True
		threading.Thread(target=self._server.serve_forever, daemon=True).start()

	def mcp_config(self):
		port = self._server.server_address[1]
		return json.dumps({"mcpServers": {SERVER_NAME: {
			"type": "http",
			"url": f"http://{LOOPBACK_HOST}:{port}/mcp",
			"headers": {"Authorization": f"Bearer {self._token}"},
		}}})

	def is_authorized(self, header):
		return hmac.compare_digest((header or "").encode("utf-8"), f"Bearer {self._token}".encode("utf-8"))

	def handle(self, message):
		method = message.get("method")
		params = message.get("params") or {}
		if method == "initialize":
			result = {
				"protocolVersion": params.get("protocolVersion", DEFAULT_PROTOCOL_VERSION),
				"capabilities": {"tools": {}},
				"serverInfo": {"name": SERVER_NAME, "version": "1"},
			}
		elif method == "ping":
			result = {}
		elif method == "tools/list":
			result = {"tools": [TOOL]}
		elif method == "tools/call" and params.get("name") == TOOL_NAME:
			result = self._call_tool(params.get("arguments") or {})
		else:
			return {
				"jsonrpc": "2.0",
				"id": message["id"],
				"error": {"code": JSONRPC_METHOD_NOT_FOUND, "message": f"Unknown method: {method}"},
			}
		return {"jsonrpc": "2.0", "id": message["id"], "result": result}

	def _call_tool(self, arguments):
		actions = arguments.get("actions")
		problem = validate_actions(actions)
		if problem:
			return tool_result(problem, is_error=True)
		call = ToolCall(actions or [{"type": "screenshot"}])
		with self._lock:
			if self._closed:
				return tool_result(SESSION_ENDED_TEXT, is_error=True)
			self._pending.add(call)
		try:
			self._on_tool_call(call)
			return call.wait()
		finally:
			with self._lock:
				self._pending.discard(call)

	def close(self):
		with self._lock:
			self._closed = True
			pending = list(self._pending)
		for call in pending:
			call.answer(SESSION_ENDED_TEXT, is_error=True)
		self._server.shutdown()
		self._server.server_close()


def _make_handler(bridge):
	class Handler(BaseHTTPRequestHandler):
		def log_message(self, format, *args):
			pass

		def _reply(self, status, body=None):
			data = json.dumps(body).encode("utf-8") if body is not None else b""
			self.send_response(status)
			if body is not None:
				self.send_header("Content-Type", "application/json")
			self.send_header("Content-Length", str(len(data)))
			self.end_headers()
			self.wfile.write(data)

		def do_GET(self):
			self._reply(405)

		def do_DELETE(self):
			self._reply(405)

		def do_POST(self):
			if not bridge.is_authorized(self.headers.get("Authorization")):
				self._reply(401)
				return
			try:
				message = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
			except ValueError:
				self._reply(400)
				return
			if not isinstance(message, dict) or "id" not in message:
				self._reply(202)
				return
			self._reply(200, bridge.handle(message))

	return Handler
