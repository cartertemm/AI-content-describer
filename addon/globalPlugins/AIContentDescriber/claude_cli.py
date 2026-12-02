# Runs the user's installed Claude Code for the AI Content Describer NVDA add-on
# Copyright (C) 2023 - 2026, Carter Temm
# This add-on is free software, licensed under the terms of the GNU General Public License (version 2).
# For more details see: https://www.gnu.org/licenses/gpl-2.0.html

import json
import os
import shutil
import subprocess
import tempfile

import addonHandler
import globalVars
import logHandler

log = logHandler.log

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	log.warning("Couldn't initialise translations. Is this addon running from NVDA's scratchpad directory?")

EXECUTABLE_NAME = "claude.exe"
NOT_SIGNED_IN_TEXT = "Not logged in"
USAGE_LIMIT_TEXT = "You've hit your"
UNKNOWN_OPTION_TEXT = "unknown option"
MAX_ERROR_DETAIL_CHARS = 500
KILL_WAIT_SECONDS = 5


class ClaudeCLIError(Exception):
	"""A Claude Code failure. The message is ready to speak to the user."""


def find_executable(custom_path):
	"""Return the path to claude.exe. This is the custom path if one is set, then PATH, then the native installer's folder."""
	if custom_path:
		if os.path.isabs(custom_path) and custom_path.lower().endswith(".exe") and os.path.isfile(custom_path):
			return os.path.abspath(custom_path)
		raise ClaudeCLIError(
			# Translators: spoken when the Claude Code path in the settings is wrong. {path} is the path.
			_("Claude Code wasn't found at {path}. "
				"Correct the Claude Code path in the settings, or leave it empty.").format(path=custom_path)
		)
	# shutil.which() can search the current folder on Windows, which could hold an untrusted claude.exe.
	folders = [folder.strip('"') for folder in os.environ.get("PATH", "").split(os.pathsep)]
	# Python 3.7 reads HOME before USERPROFILE in expanduser().
	folders.append(os.path.join(os.environ.get("USERPROFILE", ""), ".local", "bin"))
	for folder in folders:
		if not folder or not os.path.isabs(folder):
			continue
		candidate = os.path.join(folder, EXECUTABLE_NAME)
		if os.path.isfile(candidate):
			return candidate
	raise ClaudeCLIError(
		# Translators: spoken when Claude Code can't be found on the computer
		_("Claude Code wasn't found. Install Claude Code, or set the Claude Code path in the settings.")
	)


def build_command(executable, model, system_prompt, effort):
	command = [
		executable,
		"-p",
		"--input-format", "stream-json",
		"--output-format", "stream-json",
		"--verbose",
		"--model", model,
		"--system-prompt", system_prompt,
		"--tools", "",
		"--no-session-persistence",
		"--safe-mode",
		"--strict-mcp-config",
		"--disable-slash-commands",
	]
	if effort:
		command += ["--effort", effort]
	return command


# How long Claude Code waits for a computer tool call, in milliseconds. A call stays open while the
# user approves an action or has the session paused.
COMPUTER_TOOL_TIMEOUT_MS = 24 * 60 * 60 * 1000


def build_computer_command(executable, model, system_prompt, effort, mcp_config, allowed_tool):
	command = [
		executable,
		"-p",
		"--input-format", "stream-json",
		"--output-format", "stream-json",
		"--verbose",
		"--model", model,
		"--system-prompt", system_prompt,
		"--tools", "",
		# --safe-mode also turns off the MCP server below. An empty --setting-sources keeps out the
		# user's CLAUDE.md and settings files instead.
		"--setting-sources", "",
		"--mcp-config", mcp_config,
		"--strict-mcp-config",
		"--allowedTools", allowed_tool,
		"--no-session-persistence",
		"--disable-slash-commands",
	]
	if effort:
		command += ["--effort", effort]
	return command


def start_computer_process(executable, model, system_prompt, effort, mcp_config, allowed_tool):
	"""Start Claude Code for a computer control session. Returns the process and its working folder."""
	_refuse_secure_screen()
	work_dir = tempfile.mkdtemp(prefix="aicd-claude-")
	try:
		process = subprocess.Popen(
			build_computer_command(executable, model, system_prompt, effort, mcp_config, allowed_tool),
			stdin=subprocess.PIPE,
			stdout=subprocess.PIPE,
			stderr=subprocess.PIPE,
			cwd=work_dir,
			env=dict(
				os.environ,
				MCP_TOOL_TIMEOUT=str(COMPUTER_TOOL_TIMEOUT_MS),
				CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT=str(COMPUTER_TOOL_TIMEOUT_MS),
			),
			creationflags=subprocess.CREATE_NO_WINDOW,
		)
	except OSError as error:
		shutil.rmtree(work_dir, ignore_errors=True)
		log.error("Couldn't start Claude Code for computer control", exc_info=True)
		# No cause: the computer control loop retries errors caused by an OSError as network errors.
		raise ClaudeCLIError(
			# Translators: spoken when Claude Code can't be started. {error} is the system's error message.
			_("Claude Code couldn't start: {error}").format(error=error)
		) from None
	return process, work_dir


def _api_error_text(event):
	content = (event.get("message") or {}).get("content") or []
	if isinstance(content, str):
		return content.strip()
	return " ".join(
		block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"
	).strip()


def describe_api_error(event):
	text = _api_error_text(event)[:MAX_ERROR_DETAIL_CHARS]
	if event.get("error") == "authentication_failed" or text.startswith(NOT_SIGNED_IN_TEXT):
		# Translators: spoken when Claude Code is not signed in. "claude" is a command, don't translate it.
		return _("Claude Code is not signed in. Open a terminal, run claude, and sign in. Then try again.")
	if event.get("api_error") == "usage_limit_reached" or text.startswith(USAGE_LIMIT_TEXT):
		# Translators: spoken when the Claude plan's usage limit is reached.
		# {details} is Claude Code's English message, which names the limit and when it resets.
		return _("Claude usage limit reached. {details}").format(details=text)
	# Translators: spoken after "Claude Code reported an error:" when Claude Code gives no details
	detail = text or str(event.get("error") or _("no details were given"))
	# Translators: spoken when Claude Code reports an error. {error} is Claude Code's English message.
	return _("Claude Code reported an error: {error}").format(error=detail)


def parse_output(stdout, stderr, returncode):
	"""Return the response text from Claude Code's stream-json output, or raise ClaudeCLIError."""
	api_error = None
	result = None
	for line in stdout.splitlines():
		try:
			event = json.loads(line)
		except ValueError:
			continue
		if not isinstance(event, dict):
			continue
		if event.get("type") == "assistant" and event.get("is_api_error_message"):
			api_error = event
		elif event.get("type") == "result":
			result = event
	text = (result or {}).get("result")
	if result is None or result.get("is_error") or returncode:
		if api_error is not None:
			raise ClaudeCLIError(describe_api_error(api_error))
		if UNKNOWN_OPTION_TEXT in stderr:
			raise ClaudeCLIError(
				# Translators: spoken when the installed Claude Code is too old. "claude update" is a command, don't translate it.
				_("This version of Claude Code is too old. Open a terminal, run claude update, and try again.")
			)
		detail = (text if isinstance(text, str) and text.strip() else stderr.strip())
		if not detail:
			raise ClaudeCLIError(
				# Translators: spoken when Claude Code stops without a message. {code} is its exit code.
				_("Claude Code stopped with exit code {code} and gave no details. Try again.").format(code=returncode)
			)
		raise ClaudeCLIError(
			# Translators: spoken when Claude Code reports an error. {error} is Claude Code's English message.
			_("Claude Code reported an error: {error}").format(error=detail[:MAX_ERROR_DETAIL_CHARS])
		)
	if not isinstance(text, str) or not text.strip():
		# Translators: spoken when Claude Code's response has no text
		raise ClaudeCLIError(_("Claude Code returned no text. Try again."))
	return text


def kill_tree(process):
	"""Stop Claude Code and every process it started, so none of them keeps the output pipes open."""
	taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
	try:
		subprocess.run(
			[taskkill, "/F", "/T", "/PID", str(process.pid)],
			stdin=subprocess.DEVNULL,
			stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL,
			creationflags=subprocess.CREATE_NO_WINDOW,
			timeout=KILL_WAIT_SECONDS,
		)
	except (OSError, subprocess.TimeoutExpired):
		log.warning("Couldn't stop Claude Code's process tree", exc_info=True)
	process.kill()


def _refuse_secure_screen():
	# Redundant: the add-on is disabled on secure screens. This also protects against starting
	# an external program there, where NVDA runs with system privileges.
	if globalVars.appArgs.secure:
		# Translators: error when something tries to run Claude Code on a Windows secure screen
		raise ClaudeCLIError(_("Claude Code can't be used on secure screens."))


def run(executable, content, model, system_prompt, effort, timeout):
	"""Send one user message made of Anthropic content blocks to Claude Code and return the response text."""
	_refuse_secure_screen()
	message = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
	work_dir = tempfile.mkdtemp(prefix="aicd-claude-")
	try:
		try:
			process = subprocess.Popen(
				build_command(executable, model, system_prompt, effort),
				stdin=subprocess.PIPE,
				stdout=subprocess.PIPE,
				stderr=subprocess.PIPE,
				cwd=work_dir,
				creationflags=subprocess.CREATE_NO_WINDOW,
			)
		except OSError as error:
			raise ClaudeCLIError(
				# Translators: spoken when Claude Code can't be started. {error} is the system's error message.
				_("Claude Code couldn't start: {error}").format(error=error)
			) from error
		try:
			stdout, stderr = process.communicate(message.encode("utf-8"), timeout=timeout)
		except subprocess.TimeoutExpired:
			kill_tree(process)
			try:
				process.communicate(timeout=KILL_WAIT_SECONDS)
			except subprocess.TimeoutExpired:
				log.warning("Claude Code's output pipes stayed open after it was stopped")
			raise ClaudeCLIError(
				# Translators: spoken when Claude Code doesn't answer in time. {seconds} is the timeout setting.
				_("Claude Code didn't respond within {seconds} seconds. "
					"Try again, or increase the timeout in the settings.").format(seconds=timeout)
			)
	finally:
		shutil.rmtree(work_dir, ignore_errors=True)
	return parse_output(stdout.decode("utf-8", "replace"), stderr.decode("utf-8", "replace"), process.returncode)
