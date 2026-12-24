import threading
import webbrowser

import tones
import ui
import wx
from gui import guiHelper
from gui import nvdaControls
from gui import settingsDialogs
import addonHandler
import logHandler
log = logHandler.log

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	log.warning("Couldn't initialise translations. Is this addon running from NVDA's scratchpad directory?")

import description_service
import openrouter_auth

# Gives NVDA time to report the new focus, which could interrupt a message.
MESSAGE_DELAY_MS = 500


class ModelsDialog(settingsDialogs.MultiCategorySettingsDialog):
	# translators: the title of the model configuration dialog.
	title = _("Model configuration")
	categoryClasses = []
	parent = None


class BaseModelSettingsPanel(settingsDialogs.SettingsPanel):
	model = None
	def makeSettings(self, settingsSizer):
		self.bind_events()
		self.populate_values()

	def add_about_button(self, sHelper):
		# translators: the button in the model configuration dialog that provides information on the selected model
		self.about_button = sHelper.addItem(wx.Button(self, label=_("About this model")))

	def add_api_key_field(self, sHelper):
		# Translators: The label for the API key field in the model configuration dialog
		self.api_key = sHelper.addLabeledControl(_("API key"), wx.TextCtrl)

	def add_base_url_field(self, sHelper):
		# Translators: The label for the base URL field in the model configuration dialog
		self.base_url = sHelper.addLabeledControl(_("Base URL"), wx.TextCtrl)

	def add_model_name_field(self, sHelper):
		# Translators: The label for the model name field in the model configuration dialog
		self.chosen_model = sHelper.addLabeledControl(_("Model name"), wx.TextCtrl)

	def add_list_models_button(self, sHelper):
		# Translators: The label for the list models button in the model configuration dialog
		self.list_models_button = sHelper.addItem(wx.Button(self, label=_("List models")))

	def add_prompt_field(self, sHelper):
		# Translators: The label for the prompt field in the model configuration dialog
		self.prompt = sHelper.addLabeledControl(_("Prompt"), wx.TextCtrl, style=wx.TE_MULTILINE)
		# Translators: The label for the button that resets the prompt to its default in the settings dialog
		self.reset_prompt = sHelper.addItem(wx.Button(self, label=_("Reset prompt to default")))

	def add_max_tokens_field(self, sHelper):
		# Translators: The label for the maximum tokens chooser in the model configuration dialog
		self.max_tokens = sHelper.addLabeledControl(_("Maximum tokens"), nvdaControls.SelectOnFocusSpinCtrl, min=1, max=8192)

	def add_effort_field(self, sHelper):
		# Translators: The label for the effort chooser in the model configuration dialog. Effort controls how much the model thinks before answering.
		self.effort = sHelper.addLabeledControl(_("Effort"), wx.Choice, choices=self.model.effort_levels)

	def add_timeout_field(self, sHelper):
		# Translators: The label for the timeout chooser in the model configuration dialog
		self.timeout = sHelper.addLabeledControl(_("Seconds to wait for a response before timing out"), nvdaControls.SelectOnFocusSpinCtrl, min=1)

	def populate_values(self):
		if hasattr(self, "api_key"):
			self.api_key.SetValue(self.model.api_key)
		if hasattr(self, "base_url"):
			self.base_url.SetValue(self.model.base_url)
		if hasattr(self, "chosen_model"):
			self.chosen_model.SetValue(self.model.chosen_model)
		if hasattr(self, "prompt"):
			self.prompt.SetValue(self.model.prompt)
		if hasattr(self, "max_tokens"):
			self.max_tokens.SetValue(self.model.max_tokens)
		if hasattr(self, "effort"):
			self.effort.SetStringSelection(self.model.effort)
		if hasattr(self, "timeout"):
			self.timeout.SetValue(self.model.timeout)

	def onSave(self):
		if hasattr(self, "api_key"):
			self.model.api_key = self.api_key.GetValue()
		if hasattr(self, "base_url"):
			self.model.base_url = self.base_url.GetValue()
		if hasattr(self, "chosen_model"):
			self.model.chosen_model = self.chosen_model.GetValue()
		if hasattr(self, "prompt"):
			self.model.prompt = self.prompt.GetValue()
		if hasattr(self, "max_tokens"):
			self.model.max_tokens = self.max_tokens.GetValue()
		if hasattr(self, "effort"):
			self.model.effort = self.effort.GetStringSelection()
		if hasattr(self, "timeout"):
			self.model.timeout = self.timeout.GetValue()
		self.model.save_config()
		if models_dialog_parent is not None:
				models_dialog_parent.populate_values()  # mainly to refresh the list of available models

	def bind_events(self):
		if hasattr(self, "reset_prompt"):
			self.Bind(wx.EVT_BUTTON, self.on_prompt_reset, self.reset_prompt)
		if hasattr(self, "about_button"):
			self.Bind(wx.EVT_BUTTON, self.on_about, self.about_button)
		if hasattr(self, "list_models_button"):
			self.Bind(wx.EVT_BUTTON, self.on_list_models, self.list_models_button)

	def on_prompt_reset(self, event):
		self.prompt.SetValue(self.model.DEFAULT_PROMPT)
		self.prompt.SetFocus()

	def on_about(self, event):
		wx.MessageBox(
			# translators: the title for the about model message box
			caption=_("About model"),
			message=self.model.description,
			style=wx.ICON_INFORMATION|wx.CENTER
		)

	def on_list_models(self, event):
		base_url = self.base_url.GetValue()
		if self.model.needs_base_url and not base_url:
			self.base_url.SetFocus()
			return
		kwargs = {}
		if hasattr(self, 'api_key'):
			kwargs['api_key'] = self.api_key.GetValue()
		self.models = self.model.list_model_names(self.base_url.GetValue(), **kwargs)
		if len(self.models) == 0:
			# Translators: The message spoken when there were no models found.
			import ui
			ui.message(_("No models were found. Please install one, then try again."))
			return
		dlg = ModelListDialog(self)
		dlg.ShowModal()
		self.chosen_model.SetFocus()


class ModelListDialog(settingsDialogs.SettingsDialog):
	# Translators: the label for the list models dialog
	title = _("Select a model")
	models = []
	def postInit(self):
		self.models_list.SetFocus()

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		# Translators: Label of the model combo box in the choose model dialog
		label = _("Model:")
		self.models_list = sHelper.addLabeledControl(label, wx.Choice, choices=[])
		self.update_models_list()

	def update_models_list(self):
		self.models_list.Clear()
		chosen_model = self.Parent.chosen_model.GetValue()
		self.models_list.AppendItems(self.Parent.models)
		try:
			index = self.Parent.models.index(chosen_model)
			self.models_list.SetSelection(index)
		except Exception:
			pass

	def onOk(self, event):
		if not self.Parent.models:
			return
		parent = self.GetParent()
		model_selection = self.models_list.GetStringSelection()
		if model_selection:
			parent.chosen_model.SetValue(model_selection)
		super().onOk(event)


class OpenAIConfigurationPanel(BaseModelSettingsPanel):
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_api_key_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		if self.model.effort_levels:
			self.add_effort_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class GPT54ConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT54()
	title = model.name


class GPT54MiniConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT54Mini()
	title = model.name


class GPT55ConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT55()
	title = model.name


class GPT55ProConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT55Pro()
	title = model.name


class GPT6AstraConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT6Astra()
	title = model.name


class GPT61SolConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT61Sol()
	title = model.name


class GPT61TerraConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT61Terra()
	title = model.name


class GPT6LunaConfigurationPanel(OpenAIConfigurationPanel):
	model = description_service.GPT6Luna()
	title = model.name


class OpenRouterSignInDialog(wx.Dialog):
	"""Waits while the user signs in to OpenRouter in the browser, then sets either key or error."""

	def __init__(self, parent):
		# Translators: the title of the dialog shown while the user signs in to OpenRouter in the web browser
		super().__init__(parent, title=_("Sign in to OpenRouter"))
		self.key = None
		self.error = None
		self._server = None
		sizer = wx.BoxSizer(wx.VERTICAL)
		# Translators: shown while the user signs in to OpenRouter in the web browser. Authorize is a button on the OpenRouter website.
		message = _("Your browser opened OpenRouter. Sign in, then choose Authorize. NVDA will continue when you are done.")
		sizer.Add(wx.StaticText(self, label=message), flag=wx.ALL, border=10)
		sizer.Add(self.CreateButtonSizer(wx.CANCEL), flag=wx.ALL | wx.ALIGN_CENTER, border=10)
		self.SetSizerAndFit(sizer)
		self.CentreOnParent()

	def open_browser(self):
		self._verifier, challenge = openrouter_auth.make_pkce_pair()
		self._server = openrouter_auth.CallbackServer(lambda code: wx.CallAfter(self._on_callback, code))
		if not webbrowser.open(openrouter_auth.build_auth_url(challenge, self._server.callback_url)):
			# Translators: error reported when the add-on cannot open the web browser
			raise RuntimeError(_("The browser could not be opened."))

	def stop_server(self):
		if self._server:
			threading.Thread(target=self._server.stop, daemon=True).start()

	def _on_callback(self, code):
		if code:
			threading.Thread(target=self._exchange_code, args=(code,), daemon=True).start()
		else:
			# Translators: spoken when the user does not authorize the add-on on the OpenRouter website
			self._finish(error=_("Sign-in was not completed."))

	def _exchange_code(self, code):
		try:
			result = {"key": openrouter_auth.exchange_code(code, self._verifier)}
		except Exception as e:
			log.error(f"OpenRouter sign-in failed: {e}")
			result = {"error": str(e)}
		wx.CallAfter(self._finish, **result)

	def _finish(self, key=None, error=None):
		if not self or not self.IsModal():
			return
		self.key = key
		self.error = error
		self.EndModal(wx.ID_OK)


class OpenRouterConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.OpenRouter()
	title = model.name
	is_loading_models = False

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		# Translators: the button in the model configuration dialog that signs in to OpenRouter using the web browser
		self.sign_in_button = sHelper.addItem(wx.Button(self, label=_("Sign in to OpenRouter")))
		self.add_api_key_field(sHelper)
		self.add_model_name_field(sHelper)
		self.add_list_models_button(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)

	def bind_events(self):
		super().bind_events()
		self.Bind(wx.EVT_BUTTON, self.on_sign_in, self.sign_in_button)

	def on_sign_in(self, event):
		choice = wx.MessageBox(
			# Translators: shown before the browser opens so that the user can sign in to OpenRouter
			message=_("Free providers may use your images to train AI. You can change this in your OpenRouter privacy settings."),
			# Translators: the title of the privacy notice shown before signing in to OpenRouter
			caption=_("OpenRouter privacy"),
			style=wx.OK | wx.CANCEL | wx.ICON_INFORMATION,
			parent=self,
		)
		if choice != wx.OK:
			return
		dialog = OpenRouterSignInDialog(self)
		try:
			dialog.open_browser()
			dialog.ShowModal()
		except Exception as e:
			log.error(f"OpenRouter sign-in could not start: {e}")
			dialog.error = str(e)
		finally:
			dialog.stop_server()
			key, error = dialog.key, dialog.error
			dialog.Destroy()
		if key:
			self.model.api_key = key
			self.model.save_config()
			self.api_key.SetValue(key)
			# Translators: spoken after the user signs in to OpenRouter
			wx.CallLater(MESSAGE_DELAY_MS, ui.message, _("Signed in to OpenRouter."))
		elif error:
			tones.beep(150, 200)
			# Translators: spoken when signing in to OpenRouter fails. {error} is the reason.
			message = _("Could not sign in to OpenRouter. {error}").format(error=error)
			wx.CallLater(MESSAGE_DELAY_MS, ui.message, message)

	def on_list_models(self, event):
		if self.is_loading_models:
			return
		self.is_loading_models = True
		# Translators: spoken while the add-on downloads the list of OpenRouter models
		ui.message(_("Loading models..."))
		threading.Thread(target=self._load_models, daemon=True).start()

	def _load_models(self):
		try:
			models = self.model.list_model_names()
		except Exception:
			log.exception("Could not load the OpenRouter models")
			models = None
		wx.CallAfter(self._on_models_loaded, models)

	def _on_models_loaded(self, models):
		if not self:
			return
		self.is_loading_models = False
		if models is None:
			tones.beep(150, 200)
			# Translators: spoken when the list of OpenRouter models cannot be downloaded
			ui.message(_("The models could not be loaded. Check your internet connection and try again."))
		elif not models:
			# Translators: spoken when OpenRouter has no models that can describe images
			ui.message(_("No models were found."))
		else:
			self.models = models
			ModelListDialog(self).ShowModal()
			self.chosen_model.SetFocus()


class GeminiConfigurationPanel(BaseModelSettingsPanel):
	# This used to reference the now-removed Gemini 1.5 Flash (description_service.Gemini).
	# Any current GoogleGemini subclass works here since all child panels override model/title.
	# When Gemini 2.5 Flash is discontinued, swap this for whatever replaces it.
	model = description_service.Gemini2_5Flash()
	title = model.name
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_api_key_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class Gemini2_5FlashConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini2_5Flash()
	title = model.name


class Gemini2_5FlashLiteConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini2_5FlashLite()
	title = model.name


class Gemini2_5ProConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini2_5Pro()
	title = model.name


class Gemini3_1FlashLiteConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_1FlashLite()
	title = model.name


class Gemini3_1ProPreviewConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_1ProPreview()
	title = model.name


class Gemini3_5FlashConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_5Flash()
	title = model.name


class Gemini3_5FlashLiteConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_5FlashLite()
	title = model.name


class Gemini3_6FlashConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_6Flash()
	title = model.name


class Gemini3_7FlashConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_7Flash()
	title = model.name


class Gemini3_8FlashConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini3_8Flash()
	title = model.name


class Gemini4HydrogenConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini4Hydrogen()
	title = model.name


class Gemini4ArgonConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini4Argon()
	title = model.name


class Gemini4CarbonConfigurationPanel(GeminiConfigurationPanel):
	model = description_service.Gemini4Carbon()
	title = model.name


class MistralAIConfigurationPanel(BaseModelSettingsPanel):
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_api_key_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class MistralLarge4ConfigurationPanel(MistralAIConfigurationPanel):
	model = description_service.MistralLarge4()
	title = model.name


class MistralSmall4ConfigurationPanel(MistralAIConfigurationPanel):
	model = description_service.MistralSmall4()
	title = model.name


class VivoBlueLMVisionConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.VivoBlueLMVision()
	title = model.name

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		# Translators: The label for the NVDA-CN username field.
		self.nvdacn_user = sHelper.addLabeledControl(_("NVDA-CN Username"), wx.TextCtrl)
		# Translators: The label for the NVDA-CN password field.
		self.nvdacn_pass = sHelper.addLabeledControl(_("NVDA-CN Password"), wx.TextCtrl, style=wx.TE_PASSWORD)
		self.add_prompt_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)

	def populate_values(self):
		self.nvdacn_user.SetValue(self.model.nvdacn_user or "")
		self.nvdacn_pass.SetValue(self.model.nvdacn_pass or "")
		super().populate_values()

	def onSave(self):
		self.model.nvdacn_user = self.nvdacn_user.GetValue()
		self.model.nvdacn_pass = self.nvdacn_pass.GetValue()
		super().onSave()


class OllamaConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.Ollama()
	# Translators: Requires installation
	title = model.name + _(" (requires installation)")
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_base_url_field(sHelper)
		self.add_model_name_field(sHelper)
		self.add_list_models_button(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class LlamaCPPConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.LlamaCPP()
	# Translators: Marks a model as unstable
	title = model.name + _(" (unstable)")
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_base_url_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class SeerConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.Seer()
	# Translators: Requires installation
	title = model.name + _(" (requires installation)")
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_base_url_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class ClaudeConfigurationPanel(BaseModelSettingsPanel):
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_api_key_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		if self.model.effort_levels:
			self.add_effort_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class Claude4_5SonnetConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude4_5Sonnet()
	title = model.name


class Claude4_5OpusConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude4_5Opus()
	title = model.name


class Claude4_6SonnetConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude4_6Sonnet()
	title = model.name


class Claude4_6OpusConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude4_6Opus()
	title = model.name


class Claude4_7OpusConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude4_7Opus()
	title = model.name


class Claude4_8OpusConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude4_8Opus()
	title = model.name


class Claude5SonnetConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5Sonnet()
	title = model.name


class Claude5OpusConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5Opus()
	title = model.name


class Claude5FableConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5Fable()
	title = model.name


class Claude5_1FableConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5_1Fable()
	title = model.name


class Claude5_2FableConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5_2Fable()
	title = model.name


class Claude5_5HaikuConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5_5Haiku()
	title = model.name


class Claude5_5SonnetConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5_5Sonnet()
	title = model.name


class Claude5_5OpusConfigurationPanel(ClaudeConfigurationPanel):
	model = description_service.Claude5_5Opus()
	title = model.name


class ClaudeCodeCLIConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.ClaudeCodeCLI()
	title = model.name

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.cli_model = sHelper.addLabeledControl(
			# Translators: the label for the Claude model chooser in the Local Claude CLI settings
			_("Model"), wx.Choice, choices=list(description_service.CLAUDE_CLI_MODELS.values())
		)
		self.executable_path = sHelper.addLabeledControl(
			# Translators: the label for the Claude Code path field in the Local Claude CLI settings
			_("Claude Code path (leave empty to find it automatically)"), wx.TextCtrl
		)
		self.add_prompt_field(sHelper)
		self.add_effort_field(sHelper)
		self.add_timeout_field(sHelper)
		self.cli_model.Bind(wx.EVT_CHOICE, lambda event: self.update_effort_field())
		super().makeSettings(settingsSizer)

	def update_effort_field(self):
		model = list(description_service.CLAUDE_CLI_MODELS)[self.cli_model.GetSelection()]
		self.effort.Enable(model in description_service.CLAUDE_CLI_EFFORT_MODELS)

	def populate_values(self):
		super().populate_values()
		self.cli_model.SetSelection(list(description_service.CLAUDE_CLI_MODELS).index(self.model.chosen_model))
		self.executable_path.SetValue(self.model.executable_path)
		self.update_effort_field()

	def onSave(self):
		self.model.chosen_model = list(description_service.CLAUDE_CLI_MODELS)[self.cli_model.GetSelection()]
		self.model.executable_path = self.executable_path.GetValue().strip().strip('"')
		super().onSave()


class GrokConfigurationPanel(BaseModelSettingsPanel):
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_api_key_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		if self.model.effort_levels:
			self.add_effort_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class Grok4_3ConfigurationPanel(GrokConfigurationPanel):
	model = description_service.Grok4_3()
	title = model.name


class Grok4_5ConfigurationPanel(GrokConfigurationPanel):
	model = description_service.Grok4_5()
	title = model.name


class Grok4_6ConfigurationPanel(GrokConfigurationPanel):
	model = description_service.Grok4_6()
	title = model.name


class Grok4_7ConfigurationPanel(GrokConfigurationPanel):
	model = description_service.Grok4_7()
	title = model.name


class Grok4_20NonReasoningConfigurationPanel(GrokConfigurationPanel):
	model = description_service.Grok4_20NonReasoning()
	title = model.name


class KimiConfigurationPanel(BaseModelSettingsPanel):
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_api_key_field(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class KimiK3ConfigurationPanel(KimiConfigurationPanel):
	model = description_service.KimiK3()
	title = model.name


class KimiK2_6ConfigurationPanel(KimiConfigurationPanel):
	model = description_service.KimiK2_6()
	title = model.name


class LiteLLMProxyConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.LiteLLMProxy()
	title = model.name
	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_base_url_field(sHelper)
		self.add_api_key_field(sHelper)
		self.add_model_name_field(sHelper)
		self.add_list_models_button(sHelper)
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)


class DatalabChandra2ConfigurationPanel(BaseModelSettingsPanel):
	model = description_service.DatalabChandra2()
	title = model.name

	def makeSettings(self, settingsSizer):
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.add_about_button(sHelper)
		self.add_base_url_field(sHelper)
		self.add_api_key_field(sHelper)
		self.add_model_name_field(sHelper)
		# Translators: The label for the processing mode chooser for Datalab Chandra 2
		self.mode = sHelper.addLabeledControl(_("Processing mode"), wx.Choice, choices=["fast", "balanced", "accurate"])
		self.add_prompt_field(sHelper)
		self.add_max_tokens_field(sHelper)
		self.add_timeout_field(sHelper)
		super().makeSettings(settingsSizer)

	def populate_values(self):
		super().populate_values()
		if hasattr(self, "mode"):
			mode_val = getattr(self.model, "mode", "balanced")
			if mode_val in ["fast", "balanced", "accurate"]:
				self.mode.SetStringSelection(mode_val)
			else:
				self.mode.SetStringSelection("balanced")
		self.update_convert_api_fields()

	def bind_events(self):
		super().bind_events()
		self.base_url.Bind(wx.EVT_TEXT, lambda event: self.update_convert_api_fields())

	def update_convert_api_fields(self):
		enabled = not self.model.is_convert_api(self.base_url.GetValue())
		for control in (self.prompt, self.reset_prompt, self.max_tokens):
			control.Enable(enabled)

	def onSave(self):
		if hasattr(self, "mode"):
			self.model.mode = self.mode.GetStringSelection()
		super().onSave()


description_service.OpenRouter.configurationPanel = OpenRouterConfigurationPanel
description_service.GPT54.configurationPanel = GPT54ConfigurationPanel
description_service.GPT54Mini.configurationPanel = GPT54MiniConfigurationPanel
description_service.GPT55.configurationPanel = GPT55ConfigurationPanel
description_service.GPT55Pro.configurationPanel = GPT55ProConfigurationPanel
description_service.GPT6Astra.configurationPanel = GPT6AstraConfigurationPanel
description_service.GPT61Sol.configurationPanel = GPT61SolConfigurationPanel
description_service.GPT61Terra.configurationPanel = GPT61TerraConfigurationPanel
description_service.GPT6Luna.configurationPanel = GPT6LunaConfigurationPanel
description_service.Gemini2_5Flash.configurationPanel = Gemini2_5FlashConfigurationPanel
description_service.Gemini2_5FlashLite.configurationPanel = Gemini2_5FlashLiteConfigurationPanel
description_service.Gemini2_5Pro.configurationPanel = Gemini2_5ProConfigurationPanel
description_service.Gemini3_1FlashLite.configurationPanel = Gemini3_1FlashLiteConfigurationPanel
description_service.Gemini3_1ProPreview.configurationPanel = Gemini3_1ProPreviewConfigurationPanel
description_service.Gemini3_5Flash.configurationPanel = Gemini3_5FlashConfigurationPanel
description_service.Gemini3_5FlashLite.configurationPanel = Gemini3_5FlashLiteConfigurationPanel
description_service.Gemini3_6Flash.configurationPanel = Gemini3_6FlashConfigurationPanel
description_service.Gemini3_7Flash.configurationPanel = Gemini3_7FlashConfigurationPanel
description_service.Gemini3_8Flash.configurationPanel = Gemini3_8FlashConfigurationPanel
description_service.Gemini4Hydrogen.configurationPanel = Gemini4HydrogenConfigurationPanel
description_service.Gemini4Argon.configurationPanel = Gemini4ArgonConfigurationPanel
description_service.Gemini4Carbon.configurationPanel = Gemini4CarbonConfigurationPanel
description_service.MistralLarge4.configurationPanel = MistralLarge4ConfigurationPanel
description_service.MistralSmall4.configurationPanel = MistralSmall4ConfigurationPanel
description_service.VivoBlueLMVision.configurationPanel = VivoBlueLMVisionConfigurationPanel # <-- 在这里添加
description_service.Ollama.configurationPanel = OllamaConfigurationPanel
description_service.LlamaCPP.configurationPanel = LlamaCPPConfigurationPanel
description_service.Claude4_5Sonnet.configurationPanel = Claude4_5SonnetConfigurationPanel
description_service.Claude4_5Opus.configurationPanel = Claude4_5OpusConfigurationPanel
description_service.Claude4_6Sonnet.configurationPanel = Claude4_6SonnetConfigurationPanel
description_service.Claude4_6Opus.configurationPanel = Claude4_6OpusConfigurationPanel
description_service.Claude4_7Opus.configurationPanel = Claude4_7OpusConfigurationPanel
description_service.Claude4_8Opus.configurationPanel = Claude4_8OpusConfigurationPanel
description_service.Claude5Sonnet.configurationPanel = Claude5SonnetConfigurationPanel
description_service.Claude5Opus.configurationPanel = Claude5OpusConfigurationPanel
description_service.Claude5Fable.configurationPanel = Claude5FableConfigurationPanel
description_service.Claude5_1Fable.configurationPanel = Claude5_1FableConfigurationPanel
description_service.Claude5_2Fable.configurationPanel = Claude5_2FableConfigurationPanel
description_service.Claude5_5Haiku.configurationPanel = Claude5_5HaikuConfigurationPanel
description_service.Claude5_5Sonnet.configurationPanel = Claude5_5SonnetConfigurationPanel
description_service.Claude5_5Opus.configurationPanel = Claude5_5OpusConfigurationPanel
description_service.ClaudeCodeCLI.configurationPanel = ClaudeCodeCLIConfigurationPanel
description_service.Grok4_20NonReasoning.configurationPanel = Grok4_20NonReasoningConfigurationPanel
description_service.Grok4_3.configurationPanel = Grok4_3ConfigurationPanel
description_service.Grok4_5.configurationPanel = Grok4_5ConfigurationPanel
description_service.Grok4_6.configurationPanel = Grok4_6ConfigurationPanel
description_service.Grok4_7.configurationPanel = Grok4_7ConfigurationPanel
description_service.KimiK3.configurationPanel = KimiK3ConfigurationPanel
description_service.KimiK2_6.configurationPanel = KimiK2_6ConfigurationPanel
description_service.LiteLLMProxy.configurationPanel = LiteLLMProxyConfigurationPanel
description_service.Seer.configurationPanel = SeerConfigurationPanel
description_service.DatalabChandra2.configurationPanel = DatalabChandra2ConfigurationPanel
models_dialog_parent = None


def build_model_configuration_dialog(parent=None):
	global models_dialog_parent  # I don't prefer doing this, but it's easier than fetching it on the fly
	dlg = ModelsDialog
	models_dialog_parent = parent
	for model in description_service.models:
		if hasattr(model, "configurationPanel"):
			panel = model.configurationPanel
			if panel not in dlg.categoryClasses:
				dlg.categoryClasses.append(panel)
	return dlg
