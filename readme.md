# AI Content Describer for NVDA

This add-on makes it possible to obtain detailed descriptions for images, user interface controls, and other visually inaccessible content. It can also control the active application for you, using the mouse and keyboard to complete tasks that are hard or impossible to do with a screen reader.

Leveraging the multimodal capabilities of advanced AI models and computer vision algorithms, we aim to deliver best-in-class content descriptions and increase independence overall. For more information about the underlying models, refer to the corresponding section of this document.

## Features

* Describe the focus object, navigator object, entire screen, or snap a photo from the onboard camera
* Control the computer: describe a task, and a supported model operates the active application with the mouse and keyboard while you follow along. See [Computer use](#computer-use)
* Describe any image that has been copied to the clipboard, be it a picture from an email or a path in windows explorer
* Copy an image of the focus object, navigator object, or entire screen to the clipboard, to paste into other apps
* Indicate whether the user's face is positioned at the center of the frame using computer vision algorithms (does not require paid API access)
* Free image descriptions after you sign in to OpenRouter, with no API key to copy
* If Claude Code is installed, use the Claude login you already have for descriptions and computer control, no API key required
* Use your own API keys for more models
* Supports multiple providers (OpenRouter with free models, Claude Code with your Claude login, OpenAI's GPT, Google's Gemini, Mistral, Anthropic's Claude, xAI's Grok, Moonshot AI's Kimi, vivo BlueLM Vision via NVDA-CN, Datalab Chandra 2, Ollama, llama.cpp, LiteLLM Proxy, and Seer)
* Supports a wide variety of formats including PNG (.png), JPEG (.jpeg and .jpg), WEBP (.webp), and non-animated GIF (.gif)
* Optionally caches responses to preserve API quota
* For advanced use, customize the prompt and token count to tailor information to your needs
* Ask follow-up questions and attach additional images
* Markdown rendering to easily access structured information (just enable the "open results in a browsable dialog" setting and embed e.g. "respond in Markdown" at the end of your prompts)

## Use case

There were a few primary motivations behind this project.

NVDA is capable of performing optical character recognition (OCR) out of the box, which is a game changer. If you are trying to get text out of an image or PDF document, this is what you're looking for.

However, OCR is only able to analyze data that *might* be text. It falls short at considering the context, objects and relationships conveyed in those images. And the internet is full of them. Logos, portraits, memes, icons, charts, diagrams, bar/line graphs... You name it. They're everywhere, and usually not in a format that screen reader users can interpret.
Until recently, there has been an unwavering reliance on content authors providing alternative text descriptions. While this is still a must, it's difficult to change the fact that a high standard of quality happens to be the exception, not the rule.

Now, the possibilities are almost endless. You might:

* Visualize the desktop or a specific window to understand the placement of icons when training others
* Get detailed info about the status of games, virtual machines, etc when sound is insufficient or unavailable
* Figure out what is displayed in a graph
* Demystify screenshots or screen shares in Zoom or Microsoft Teams
* Ask a supported model to help operate an inaccessible app or complete a task in the foreground window
* Ensure your face is looking clearly at the camera and that your background is professional before recording videos or participating in online meetings

## Models

* [OpenRouter](https://openrouter.ai/models): Offers free and paid models with one account. See [Free descriptions with OpenRouter](#free-descriptions-with-openrouter).
* [Claude Code](https://code.claude.com/docs/en/overview): Uses the Claude login from Claude Code on your computer, with no API key. Includes Haiku, Sonnet, and Opus. See [Using your Claude Code login](#using-your-claude-code-login).
* [OpenAI GPT models](https://platform.openai.com/docs/models): Requires an OpenAI API key. Includes the GPT-5.4 family (5.4 and 5.4 mini), the GPT-5.5 family (5.5 and 5.5 pro), the GPT-6 family (6 Astra and 6 Luna), and the GPT-6.1 family (6.1 Sol and 6.1 Terra). Computer use is supported by the GPT-5.4, GPT-5.5, GPT-6, and GPT-6.1 families.
* [Google Gemini](https://deepmind.google/models/gemini/), including 2.5 Flash, 2.5 Flash-Lite, 2.5 Pro, 3.1 Flash-Lite, 3.1 Pro Preview, 3.5 Flash, 3.5 Flash-Lite, 3.6 Flash, 3.7 Flash, 3.8 Flash, 4 Hydrogen, 4 Argon, and 4 Carbon models.
* [Anthropic Claude](https://docs.anthropic.com/claude/docs/vision), including Claude 4.5 (Sonnet, Opus), 4.6 (Sonnet, Opus), 4.7 Opus, 4.8 Opus, 5 (Sonnet, Opus, Fable), 5.1 Fable, 5.2 Fable, and 5.5 (Haiku, Sonnet, Opus). All of these support computer use.
* [Mistral](https://docs.mistral.ai/models), including Mistral Large 4 and Mistral Small 4.
* [xAI Grok](https://docs.x.ai/developers/models), including Grok 4.20 (non-reasoning), 4.3, 4.5, 4.6, and 4.7.
* [Kimi](https://platform.kimi.ai/docs/guide/use-kimi-vision-model), Moonshot AI's multimodal models, including Kimi K3 and Kimi K2.6.
* vivo BlueLM Vision: a multimodal model from vivo, accessed via a free NVDA-CN account. See the setup section below.
* [Datalab Chandra 2](https://github.com/datalab-to/chandra): State-of-the-art vision and OCR model from Datalab specializing in complex document layouts, tables, forms, handwriting, charts, and math. Supports Datalab's managed cloud API (at [datalab.to](https://www.datalab.to)) or self-hosted deployments via vLLM (using `chandra_vllm` or OpenAI-compatible `/v1` endpoints).
* [Ollama (unstable)](https://ollama.com/)
* [llama.cpp (extremely unstable and slow depending on your hardware, tested to work with llava-v1.5/1.6, BakLLaVA, Obsidian, and MobileVLM 1.7B/3B models)](https://github.com/ggerganov/llama.cpp)
* [LiteLLM Proxy](https://docs.litellm.ai/docs/proxy/quick_start): Access multiple AI models through a unified proxy server. Requires a LiteLLM proxy server URL, optionally an API key depending on your proxy configuration. Appears as "LiteLLM Proxy" in the model configuration dialog. Supports dynamic model selection and follow-up questions. Compatible with all formats (PNG, JPEG, WEBP, GIF).
* [Seer](https://github.com/recursia-lab/Seer): Runs PaliGemma2 locally via the Seer daemon. No API key or internet connection required. Note: this is a captioning-only model. Prompts and follow-up questions are not supported.

Follow the instructions provided below to get each of these working.

## Getting started

Download the latest release of the add-on from [this link](https://github.com/cartertemm/AI-content-describer/releases/latest/). Click on the file on a computer with NVDA installed, and proceed with the installation as prompted.

The first time NVDA starts with the add-on, it asks to download some extra libraries. See the `Dependencies` section of this document for details.

The quickest way to start is to sign in to OpenRouter, as described in the next section. If you already use Claude Code, you can use your Claude login instead. See [Using your Claude Code login](#using-your-claude-code-login). To use another provider, follow its instructions below to get an API key.

### Free descriptions with OpenRouter

Some free providers may use your images and prompts to train AI, and screenshots can contain private information. Before you describe anything private, check your [OpenRouter privacy settings](https://openrouter.ai/settings/privacy). As of the time of writing (November 30, 2026), training by free model providers is on by default. Obviously these defaults can change, so make sure to check your own setting. If you turn it off, fewer free models might be available and requests might fail when those models are busy. To learn more, see [Provider Logging](https://openrouter.ai/docs/guides/privacy/provider-logging).

To sign in:

1. Open NVDA settings, choose the AI Content Describer category, and press Manage models.
2. Choose OpenRouter, then press Sign in to OpenRouter.
3. Read the privacy notice and press OK. Your browser opens the OpenRouter website.
4. Sign in or create an account, then choose Authorize. You can set a spending limit or an expiration date for the key on this page.
5. Return to NVDA. NVDA says "Signed in to OpenRouter." Your key is saved automatically.
6. If another model is selected, press NVDA+shift+i, open the Model submenu, and choose OpenRouter.

Free models allow 20 requests per minute and 50 requests per day. If you have bought at least 10 USD of OpenRouter credit, the daily limit is 1000. OpenRouter can change these limits.

By default, OpenRouter chooses a free model for each request. To choose one yourself, press List models in the OpenRouter settings. Free models are at the top of the list. The list also includes paid models. You can always check the [price on the OpenRouter website](https://openrouter.ai/models) before you choose one. OpenRouter charges your account when you use a paid model.

If you already have an OpenRouter key, paste it into the API key field and press OK. You don't need to sign in.

If a paid request fails because you don't have enough credit, lower Maximum tokens in the OpenRouter settings or add credit to your account.

### Using your Claude Code login

If Claude Code is installed on your computer, the add-on can use it to describe images with the Claude login that you already use in Claude Code. You don't need an API key.

Images and messages are sent online to the AI service that's set up in Claude Code. Usage counts against your Claude plan's limits. If `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, or a variable that selects another provider (such as `CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_VERTEX`) is set in the environment, Claude Code uses it instead of your plan, which may result in charges to another account. In that case, the add-on asks before it sends the first request, and asks again if these variables change.

The add-on never reads or stores your Claude login details.

To set it up:

1. [Install Claude Code](https://code.claude.com/docs/en/setup) with the native installer. The add-on runs `claude.exe`, which npm installations might not include.
2. Open a terminal, run `claude`, and sign in. You only need to do this once.
3. Open NVDA settings, choose the AI Content Describer category, and press Manage models.
4. Choose Local Claude CLI (uses your own login), then choose Haiku, Sonnet, or Opus. Sonnet is the default. For Sonnet and Opus, you can also choose an effort level. Higher effort gives more thorough answers, but they take longer and use more of your plan's limits. Haiku doesn't support effort.
5. If the add-on can't find Claude Code, enter the full path to `claude.exe` in the Claude Code path field. Otherwise, leave it empty.
6. Press OK. Then press NVDA+shift+i, open the Model submenu, and choose Local Claude CLI (uses your own login).

### Which model should I use?

We used to provide recommendations on the cheapest and highest quality options, but the landscape is changing so rapidly that it isn't possible to keep this up-to-date.

The short answer is that most of the state-of-the-art models have gotten to a point where they are accurate for most every-day use cases, so choose the provider that you are familiar with.

Most people want to strike a balance between accuracy and cost. The [LLM arena leaderboard](https://lmarena.ai/leaderboard) (specifically the vision category) measures correctness, while [LLM pricing calculator](https://www.llm-prices.com/) outlines pricing.

If you want to use computer control, choose one of the supported OpenAI or Anthropic models listed above, or Sonnet or Opus through your Claude Code login. Computer control is not available through OpenRouter.

### Obtaining an API key from Open-AI:

1. Go to [open-AI's API key page](https://platform.openai.com/account/api-keys)
2. If you don't yet have an account, create one. If you do, log in.
3. On the API keys page, click to create a new secret key. Copy it to your clipboard.
4. Fund the account with at least $1
5. In the NVDA settings dialog, scroll down to the AI Content Describer category, then choose "manage models (alt+m)", select any of the OpenAI models (for example "GPT-6.1 Sol") as the provider, tab into the API key field, and paste the key you just generated here.

At the time of this writing, Open-AI issues credits to new developer accounts that can be used for three months, after which they are lost. Following this period, you will have to purchase credits. Typical usage shouldn't ever exceed $5.00 per month. For a point of reference, the original version of this add-on was developed for slightly under a dollar. It is always possible to login to your OpenAI account and click on "usage" to get your quota.

### Obtaining an API key from Google

1. You will first need to create a Google workspace project by going to [Google cloud console](https://console.cloud.google.com/projectcreate). Make sure you are logged in to your google account.
2. Create a name between four and thirty characters, like "Gemini" or "NVDA add-on"
3. Navigate to [Google AI studio API keys page](https://makersuite.google.com/app/apikey)
4. Click "create API key"
5. In the NVDA settings dialog, scroll down to the AI Content Describer category, then choose "manage models (alt+m)", select "Google Gemini" as your provider, tab into the API key field, and paste the key you just generated here.

### Obtaining an API key from Anthropic

1. Login to the [Anthropic console](https://console.anthropic.com/login).
2. Click on your profile -> API keys.
3. Click Create Key.
4. Enter a name for the key, like "AIContentDescriber", then click on "Create Key" and copy the value that shows up. This is what you will paste into the API key field under the Ai Content Describer category of the NVDA settings dialog -> manage models -> any Claude model (for example "Claude 5 Sonnet").
5. If you haven't already, purchase at least $5 in credits under the [anthropic plans page](https://console.anthropic.com/settings/plans).

### Obtaining an API key from Mistral

1. Sign into or create a MistralAI account by going to the [MistralAI login page](https://auth.mistral.ai/ui/login).
2. If you are creating or logging into an account for the first time, add a workspace as prompted, supplying a name and accepting the terms and conditions.
3. Once logged in, select "API keys" from the menu.
4. Click "create a new key", and copy it to your clipboard. This value is what you will paste into the API key field under the Ai Content Describer category of the NVDA settings dialog -> manage models -> Mistral Large 4 or Mistral Small 4.
5. Fund the account, if applicable.

### Obtaining an API key from Kimi (Moonshot AI)

1. Sign into or create an account on the [Kimi developer platform](https://platform.kimi.ai/).
2. Once logged in, open the API keys section of the console and create a new key.
3. Copy the key to your clipboard. This value is what you will paste into the API key field under the AI Content Describer category of the NVDA settings dialog -> manage models -> Kimi K3 (or another Kimi model).
4. Fund the account, if applicable.


### Activating the VIVO BlueLM Vision Model via NVDA-CN

This service is made available free of charge through a partnership between VIVO (vivo.com.cn) and the NVDA Chinese Community (NVDACN). It provides high-quality multimodal recognition and is the recommended model for all users, especially those getting started.

To use this model, you only need a free NVDA-CN account.

1.  Create an Account: Go to the NVDA-CN registration page: [https://nvdacn.com/admin/register.php](https://nvdacn.com/admin/register.php).
    * **Note**: The page is currently in Chinese. We recommend using your browser's built-in translation feature to complete the form.
    * You will be asked for a username, password, and a valid email address. Be sure to store your password securely, as automated password recovery is not yet implemented.
2.  Verify Your Email: Check your inbox for a verification email and click the link inside to activate your account.
3.  Configure the Add-on:
    * Open the NVDA settings dialog and navigate to the "AI Content Describer" category.
    * Select the "Manage models" button.
    * From the list of providers, choose "vivo BlueLM Vision (NVDA-CN)".
    * Enter your NVDA-CN username and password into the corresponding fields.
    * Click OK to save your credentials.

You are now set up to use the VIVO model. For any account-related issues, you can contact the NVDA-CN team at `support@nvdacn.com`.


### Setting up Ollama

This is currently the preferred option for a local setup.

Though the Ollama integration has been tested more extensively than llama.cpp, it is still less stable than calling out to an API and has been known to behave oddly under some configurations, up to and including crashes on machines that lack the required specifications.
At bare minimum, when trying this out for the first time, save all documents and anything of importance before continuing in case this happens to you.

Start by ensuring that you are able to interact with your preferred vision-capable model using the commandline interface. The steps for doing so are as follows:

1. Download the Ollama for Windows setup file from the [Ollama downloads](https://ollama.com/download) page.
2. Run this setup file. It will handle grabbing all the dependencies that your machine will need.
3. Locate the model you would like to use. A list can be found on ollama.com -> models -> vision, or [here directly](https://ollama.com/search?c=vision).
4. Download and launch this model by opening a command prompt and typing `ollama run [model_name]`, of course replacing "[model_name]" with the one you chose in step 3. For example, `ollama run llama3.2-vision`.
5. Assuming the process completed successfully, you will be placed in an interactive shell wherein it is possible to type queries and get responses from the model, think a localized (and limited) ChatGPT. Test it out by asking something (anything) to see whether it works, then type "/bye" to exit this interface.
6. Back in your console window, type `ollama list`. The first column will provide a name like "llama3.2-vision:latest".
7. Navigate to AI Content Describer settings -> manage models -> Ollama. In the model name field, enter this value and click OK -> OK. You are all set! Switch to Ollama in the model submenu and it should work after some time.

### Setting up llama.cpp

This provider is currently somewhat buggy, and your mileage may vary. It should really only be attempted by advanced users with an interest in running local self-hosted models, and the hardware to do so.

1. Download llama.cpp. At the time of this writing, this [pull request](https://github.com/ggerganov/llama.cpp/pull/5882) removes multimodal capabilities so you will want to use the [last version with support for this](https://github.com/ggerganov/llama.cpp/releases/tag/b2356).
If you are running on an Nvidia graphics adapter with CUDA support, download these prebuilt binaries:
[llama-b2356-bin-win-cublas-cu12.2.0-x64.zip](https://github.com/ggerganov/llama.cpp/releases/download/b2356/llama-b2356-bin-win-cublas-cu12.2.0-x64.zip) and [cudart-llama-bin-win-cu12.2.0-x64.zip](https://github.com/ggerganov/llama.cpp/releases/download/b2356/cudart-llama-bin-win-cu12.2.0-x64.zip)
The steps for working with a different graphics adapter are out of scope, but can be found in the llama.cpp readme.
2. Extract both of these files into the same folder.
3. Locate the quantized formats of the models you'd like to use from Huggingface. For LLaVA 1.6 Vicuna 7B: [llava-v1.6-vicuna-7b.Q4_K_M.gguf](https://huggingface.co/cjpais/llava-v1.6-vicuna-7b-gguf/blob/main/llava-v1.6-vicuna-7b.Q4_K_M.gguf) and [mmproj-model-f16.gguf](https://huggingface.co/cjpais/llava-v1.6-vicuna-7b-gguf/blob/main/mmproj-model-f16.gguf)
4. Put these files in the folder with the rest of the llama.cpp binaries.
5. From a command prompt, run the llava.cpp server binary, passing the .gguf files for the model and multimodal projector (as follows):
```
server.exe -m llava-v1.6-vicuna-7b.Q4_K_M.gguf --mmproj mmproj-model-f16.gguf
```
6. In the NVDA settings dialog, scroll down to the AI Content Describer category, then choose "manage models (alt+m)", select "llama.cpp" as your provider, tab into the base URL field, and enter the endpoint shown in the console (defaults to "http://localhost:8080").
7. Alternatively, you may omit some of these steps and run llama.cpp on a remote server with higher specs than your local machine, then enter that endpoint instead.

### Setting up LiteLLM Proxy

LiteLLM Proxy provides a unified interface to access multiple AI models through a single endpoint, simplifying model management and allowing easy switching between providers.

1. Set up a LiteLLM proxy server following the [LiteLLM proxy documentation](https://docs.litellm.ai/docs/proxy/quick_start). You can run the proxy locally or use a remote server.
2. If running locally, the quickest way to get started is:
```
pip install 'litellm[proxy]'
litellm --model gpt-4o
```
This will start a proxy server at `http://localhost:4000` that forwards requests to OpenAI's GPT-4o.
3. For production use, create a `config.yaml` file to configure multiple models and authentication. See the [LiteLLM configuration guide](https://docs.litellm.ai/docs/proxy/configs) for details.
4. In the NVDA settings dialog, scroll down to the AI Content Describer category, then choose "manage models (alt+m)", select "LiteLLM Proxy" as your provider.
5. Enter your proxy server URL in the base URL field (e.g., "http://localhost:4000" for local or your remote server URL).
6. If your proxy requires authentication, enter the API key in the API key field. If not, leave it blank.
7. Click the "List models" button to fetch available models from your proxy, then select the model you want to use from the dropdown.
8. Adjust other settings like prompt, max tokens, and timeout as needed, then click OK.

Note: The models available and their capabilities depend on your LiteLLM proxy configuration. Ensure your proxy is configured with vision-capable models for image description.

### Setting up Seer

Seer runs PaliGemma2 on your own machine with no API key or cloud connection required. Note that this is a captioning-only model; prompts and follow-up questions are not supported.

1. Install the [Seer daemon](https://github.com/recursia-lab/Seer). A one-command installer is provided for Windows (.bat) and Linux/macOS (.sh).
2. In the NVDA settings dialog, navigate to the AI Content Describer category, choose "manage models (alt+m)", and select "Seer (requires installation)".
3. The base URL defaults to `http://127.0.0.1:11435`. Leave it as-is unless you changed the daemon's port.
4. Click OK. The daemon must be running before you attempt a description.

### Setting up Datalab Chandra 2

Datalab Chandra 2 is a state-of-the-art document intelligence and OCR model specializing in complex layouts, tables, forms, handwriting, charts, and math formulas. It can be used via Datalab's managed cloud API, an on-premise container, or via a self-hosted vLLM instance.

#### Option A: Using Datalab's Cloud API (Recommended)
1. Sign up for an account at [datalab.to](https://www.datalab.to). New accounts receive free trial credits.
2. Visit the [API keys page](https://www.datalab.to/app/keys) and generate an API key.
3. In the NVDA settings dialog, navigate to the AI Content Describer category, choose "manage models (alt+m)", and select "Datalab Chandra 2".
4. Enter your API key into the "API key" field.
5. The Base URL is configured to `https://www.datalab.to/api/v1/convert` by default. You can adjust the processing mode (`fast`, `balanced`, or `accurate`) depending on your requirements.
6. Click OK. The model will now be available in the AI Content Describer menu.

#### Option B: Self-Hosted with vLLM
1. Start your local vLLM server with Chandra 2 (e.g., using `chandra_vllm` or `vllm serve datalab-to/chandra-ocr-2`). By default, the server runs on `http://localhost:8000/v1`.
2. In NVDA settings -> AI Content Describer -> Manage models -> "Datalab Chandra 2", enter your local endpoint into the "Base URL" field (e.g., `http://localhost:8000/v1`).
3. Set the model name if different from the default (`datalab-to/chandra-ocr-2`), leave the API key blank (or provide a bearer token if authentication is enabled), and click OK.

## Usage

Six hotkeys are bound by default:

* NVDA+shift+i: Pops up a menu asking whether to describe the current focus, navigator object, physical camera, entire screen, or control the computer with AI.
* NVDA+shift+u: Describe the contents of the current navigator object using AI.
* NVDA+shift+y: Describe the image (or file path to an image) on the clipboard using AI.
* NVDA+shift+j: Describe the position of your face in the frame of the selected camera. If you have multiple cameras connected, navigate to the AI content describer menu (NVDA+shift+i) and choose the one you would like to use with the "select camera" item in the face detection submenu.
* NVDA+alt+c: Open the AI conversation dialog to ask follow-up questions.
* NVDA+control+shift+p: Pause or resume an active computer control session.

Seven gestures are unbound:

* Describe the contents of the currently focused item using AI.
* Take a screenshot, then describe it using AI.
* Snap a picture using the selected camera, then describe it using AI.
* Cancel the active computer control session.
* Take a screenshot of the current focus object and copy it to the clipboard.
* Take a screenshot of the current navigator object and copy it to the clipboard.
* Take a screenshot of the entire screen and copy it to the clipboard.

The three copy commands are also in the "Copy image to clipboard" submenu of the NVDA+shift+i menu. They do not send anything to an AI service. Use them to paste a capture into Be My AI or another app that this add-on does not support. The copy replaces what was on the clipboard before.

Don't hesitate to customize these at any time from the input gestures dialog.

### Following-up on a description

Sometimes, the response you get back from an AI is insufficient. Perhaps the image is low quality, incomplete, or includes unwanted details. Maybe you want to hone in on just a certain section or take a clearer photo without losing context.
After receiving a description, you can press NVDA+alt+c, or select "Follow-up on previous description" from the AI Content Describer context menu (NVDA+shift+i). By default, the focus is set at the message field.
To add an additional image, just keep the conversation window open and use the add-on as you normally would. When a picture is taken (be it from the camera, system control, screenshot, etc.) you will be asked if you want to attach it to the current session or start a new one.

### Computer use

Computer use lets AI Content Describer control the active application with the mouse and keyboard after you describe a task. This can help with tasks that are difficult or inaccessible to complete manually.

Because this gives an AI model control of your computer, use it carefully. The add-on asks for consent before starting, reports actions as they happen, and asks before potentially risky actions. You are responsible for what it does, so please monitor the session and avoid using it for sensitive or hard-to-reverse work.

You can pause or resume computer control at any time with `NVDA+Control+Shift+P`. While paused, the add-on will not continue with the next action until you resume it.

The add-on uses tones to indicate the control state. A high beep means the model is taking control or resuming control. A low beep means control has paused, either because you paused it or because the model needs input. A short low error beep means the session stopped because of an API error.

While a control session is active, the model will announce what it is about to do before sending input. Nothing happens until that speech has finished, unless you press `Control` to interrupt the announcement and let the action continue sooner.

If the model is unsure how to complete an action, needs more information, or otherwise yields the turn back to you, the session pauses and the Computer Use dialog comes to the foreground. Type a follow-up message there to continue the conversation, or close the dialog to stop the session.

This feature only works with models that provide a computer-use tool: GPT-5.4, GPT-5.4 mini, GPT-5.5, GPT-5.5 pro, GPT-6 Astra, GPT-6.1 Sol, GPT-6.1 Terra, GPT-6 Luna, Claude 4.5 Sonnet, Claude 4.5 Opus, Claude 4.6 Sonnet, Claude 4.6 Opus, Claude 4.7 Opus, Claude 4.8 Opus, Claude 5 Sonnet, Claude 5 Opus, Claude 5 Fable, Claude 5.1 Fable, Claude 5.2 Fable, Claude 5.5 Haiku, Claude 5.5 Sonnet, and Claude 5.5 Opus, or Sonnet and Opus through your Claude Code login (see above). Other models can describe images, but they do not provide the structured mouse and keyboard actions needed for computer control.

When using computer control through your Claude Code login, Haiku can't be used due to accuracy issues.

To use computer control:

1. Configure and select one of the supported models.
2. Open the application or window you want the model to work with.
3. Press `NVDA+shift+i`, then choose "Control computer...".
4. Type the task you want performed and press Send.
5. Review the consent prompt. If you allow the session, monitor the actions and approve or cancel any risky action prompts.

Note: This should be considered a beta feature, and we are actively taking steps to harden the implementation.

## Dependencies

Some of the libraries this add-on needs are too large to include in the add-on package. Instead, the first time NVDA starts with the add-on installed, you are asked whether to download them. Select yes, wait for the download to finish, and NVDA restarts.

The download is a zip file of about 35 to 70 MB, depending on your NVDA version. It comes from the [libs-release](https://github.com/cartertemm/AI-content-describer/releases/tag/libs-release) page of this repository. If GitHub can't be reached, the add-on offers to try a mirror provided by the Chinese NVDA community.

The zip contains:

* [NumPy](https://numpy.org/): math on arrays, required by OpenCV.
* [OpenCV](https://opencv.org/) (`cv2`): finds your face in webcam images for the face detection feature.
* [Pillow](https://python-pillow.org/) (`PIL`): captures screenshots and converts them to images the AI models can read.
* [Markdown](https://python-markdown.github.io/): shows descriptions with formatting, such as headings, lists, and tables.
* [pygrabber](https://github.com/andreaschiavinato/python_grabber): lists the webcams on your computer.
* A few modules from the Python standard library that NVDA does not include (`html`, `xml`, `pathlib`, `secrets`, and `_markupbase`). The libraries above need them.

The files go in a folder named `aic-py-` followed by NVDA's Python version, such as `aic-py-3.13`. This folder is in your NVDA user configuration folder, usually `%APPDATA%\nvda`. Each Python version gets its own folder, meaning that the add-on downloads the libraries again when a new NVDA release changes its Python version. Uninstalling the add-on deletes the folder for NVDA's current Python version.

If the download doesn't work, you can install the libraries yourself. Download `aic-py-3.13.zip` (or the file for your NVDA's Python version) from the libs-release page, extract it into your NVDA user configuration folder, and restart NVDA.

## Building the add-on

To create the add-on package from source, you will need:

* a Python distribution (3.7 or later is recommended). Check the [Python Website](https://www.python.org) for Windows Installers. Please note that at present, preparing the NVDA source code and included third party modules requires the 32-bit version of Python 3.7.
* Scons - [Website](https://www.scons.org/) - version 4.3.0 or later. You can install it via PIP. `pip install scons`
* Markdown 3.3.0 or later. `pip install markdown`

Then open your terminal of choice:

```
git clone https://github.com/cartertemm/AI-content-describer.git
cd AI-content-describer
scons
```

After the `scons` command is finished executing, a *.nvda-addon file will be placed in the root of this repository ready for testing and release.

If you add additional strings that need to be translated, it is important to rebuild the .pot file like so:

```
scons pot
```

## How to translate?

On a windows machine:

* download [poedit](https://poedit.net/). This is the software you will use to translate each message from English.
* download the .pot file with all the strings [here](https://raw.githubusercontent.com/cartertemm/AI-content-describer/main/AIContentDescriber.pot)
* Open the file you just downloaded in the poedit program. Click "Create new translation" in the window that appears, then select the target language.
* Go through and convert the contents of the source text into the target language, then paste it into the translation field. For extra help, feel free to right click the list item -> code occurrences, then go up a line to read the comment starting with "# Translators: ". These comments are additionally made available in one place in the .pot file.
* When done, click file -> save or press ctrl+s then choose a location for the new .mo and .po file to be stored. These are the files that should be emailed to me or attached in a pull request.
* Translate the contents of readme.md (this file). Attach it too!

## Contributions

All are highly appreciated and will be credited.
The following people have worked on the addon.

* [Cary Rowen](https://github.com/cary-rowen): made the add-on function for Chinese users via dependency mirroring, added support for the Vivo Blue provider
* [Mazen](https://github.com/mzanm): markdown implementation, other code contributions
* [Kostenkov-2021](https://github.com/Kostenkov-2021): Russian translation
* [Nidza07](https://github.com/nidza07): Serbian translation
* [Heorhii Halas](nvda.translation.uk@gmail.com) and [George-br](https://github.com/George-br): Ukrainian translation
* [Umut Korkmaz](umutkork@gmail.com): Turkish translation
* [Platinum_Hikari](urbain_onces.0r@icloud.com): French translation
* [Lukas](https://4sensegaming.cz): Czech translation
* [Michaela](https://technologiebezzraku.sk): Slovak translation
* [loginerror](https://github.com/theloginerror): Polish translation

Facing a problem? Submit it to the [issue tracker](https://github.com/cartertemm/AI-content-describer/issues)

Have a suggestion for a new feature? Create a ticket for that as well, and we can talk about implementing it. Pull requests without associated issues will be reviewed, but are likely to take up more time for everyone, especially if I decide the new fix or functionality needs to work differently than what was proposed.

Translations are welcomed with open arms. The more people that can access this powerful technology, the better!

If you don't have Github, or prefer not to use it, you can [shoot me an email](mailto:carter@ctemm.me) - carter (at) ctemm (dot) me.

Thanks for the support!
