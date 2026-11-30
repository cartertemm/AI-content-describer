# OpenRouter browser sign-in for the AI Content Describer NVDA add-on
# Copyright (C) 2026, Carter Temm
# This add-on is free software, licensed under the terms of the GNU General Public License (version 2).
# For more details see: https://www.gnu.org/licenses/gpl-2.0.html


import base64
import hashlib
import http.server
import json
import os
import threading
import urllib.parse

import addonHandler
import logHandler

log = logHandler.log

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	log.warning("Couldn't initialise translations. Is this addon running from NVDA's scratchpad directory?")

import description_service

AUTH_URL = "https://openrouter.ai/auth"
KEY_EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
KEY_LABEL = "AI Content Describer (NVDA)"
CHALLENGE_METHOD = "S256"
CALLBACK_PATH = "/callback"
EXCHANGE_TIMEOUT_SECONDS = 30
# Encodes to 64 characters. PKCE allows 43 to 128.
VERIFIER_BYTES = 48


def make_pkce_pair():
	verifier = base64.urlsafe_b64encode(os.urandom(VERIFIER_BYTES)).decode("ascii")
	digest = hashlib.sha256(verifier.encode("ascii")).digest()
	challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
	return verifier, challenge


def build_auth_url(challenge, callback_url):
	return AUTH_URL + "?" + urllib.parse.urlencode({
		"callback_url": callback_url,
		"code_challenge": challenge,
		"code_challenge_method": CHALLENGE_METHOD,
		"key_label": KEY_LABEL,
	})


def exchange_code(code, verifier):
	"""Trade a sign-in code for an API key. Raises an exception on failure."""
	body = {"code": code, "code_verifier": verifier, "code_challenge_method": CHALLENGE_METHOD}
	response = description_service.post(
		url=KEY_EXCHANGE_URL,
		headers={"Content-Type": "application/json"},
		data=json.dumps(body).encode("utf-8"),
		timeout=EXCHANGE_TIMEOUT_SECONDS,
		quiet=True,
	)
	key = json.loads(response.decode("utf-8")).get("key")
	if not key:
		# Translators: error reported when OpenRouter accepts the sign-in but does not return an API key
		raise RuntimeError(_("OpenRouter did not return an API key."))
	return key


class CallbackHandler(http.server.BaseHTTPRequestHandler):
	def do_GET(self):
		url = urllib.parse.urlparse(self.path)
		if url.path != CALLBACK_PATH:
			self.send_error(404)
			return
		code = urllib.parse.parse_qs(url.query).get("code", [None])[0]
		self.server.report_result(code)
		if code:
			# Translators: shown in the web browser after the user authorizes the add-on on the OpenRouter website
			message = _("You can close this tab and return to NVDA.")
		else:
			# Translators: shown in the web browser when the user does not authorize the add-on on the OpenRouter website
			message = _("Sign-in was not completed. You can close this tab and return to NVDA.")
		page = f"<!doctype html><title>{message}</title><p>{message}</p>".encode("utf-8")
		self.send_response(200)
		self.send_header("Content-Type", "text/html; charset=utf-8")
		self.send_header("Content-Length", str(len(page)))
		self.end_headers()
		self.wfile.write(page)

	def log_message(self, *args):
		"""Log nothing, because the request line contains the sign-in code."""


class CallbackServer(http.server.ThreadingHTTPServer):
	"""Waits for the browser to return from OpenRouter.

	Browsers can hold idle connections open. They would block a server that has only one thread.
	on_result is called once, on a server thread, with the code. It is None if the user did not authorize.
	"""

	def __init__(self, on_result):
		super().__init__(("127.0.0.1", 0), CallbackHandler)
		self._on_result = on_result
		self._result_lock = threading.Lock()
		self.callback_url = f"http://localhost:{self.server_address[1]}{CALLBACK_PATH}"
		threading.Thread(target=self.serve_forever, daemon=True).start()

	def report_result(self, code):
		with self._result_lock:
			on_result, self._on_result = self._on_result, None
		if on_result:
			on_result(code)

	def stop(self):
		"""Blocks until the server stops, so do not call this on the UI thread."""
		self.shutdown()
		self.server_close()
