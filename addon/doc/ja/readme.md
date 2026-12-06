# NVDA 用 AI Content Describer

このアドオンを使うと、画像、ユーザーインターフェースのコントロール、その他の視覚的にアクセスできないコンテンツについて、詳細な説明を取得できます。また、アクティブなアプリケーションをマウスとキーボードで代わりに操作し、スクリーンリーダーでは難しい、または不可能な作業を完了させることもできます。

高度な AI モデルのマルチモーダル機能とコンピュータービジョンのアルゴリズムを活用して、最高水準のコンテンツ説明を提供し、利用者の自立を高めることを目指しています。基盤となるモデルの詳細については、このドキュメントの該当するセクションを参照してください。

## 機能

* フォーカスオブジェクト、ナビゲーターオブジェクト、画面全体の説明、または内蔵カメラで撮影した写真の説明
* コンピューターの操作: 作業内容を伝えると、対応モデルがアクティブなアプリケーションをマウスとキーボードで操作します。利用者は操作の様子を確認できます。[コンピューター操作](#コンピューター操作)を参照してください
* クリップボードにコピーした任意の画像の説明。メールに添付された画像でも、Windows エクスプローラーのパスでも使えます
* フォーカスオブジェクト、ナビゲーターオブジェクト、画面全体の画像をクリップボードにコピーし、他のアプリに貼り付け
* コンピュータービジョンのアルゴリズムで、顔がフレームの中央にあるかどうかを通知 (有料の API アクセスは不要)
* OpenRouter にサインインすれば、API キーをコピーしなくても無料で画像の説明を取得可能
* Claude Code がインストールされていれば、すでにお持ちの Claude のログインを使って、説明の取得とコンピューター操作が可能 (API キーは不要)
* 自分の API キーを使って、さらに多くのモデルを利用可能
* 複数のプロバイダーに対応 (無料モデルのある OpenRouter、Claude のログインを使う Claude Code、OpenAI の GPT、Google の Gemini、Mistral Large 4、Anthropic の Claude、xAI の Grok、Moonshot AI の Kimi、NVDA-CN 経由の vivo BlueLM Vision、Datalab Chandra 2、Ollama、llama.cpp、LiteLLM Proxy、Seer)
* PNG (.png)、JPEG (.jpeg と .jpg)、WEBP (.webp)、アニメーションなしの GIF (.gif) など、幅広い形式に対応
* API の利用枠を節約するため、応答をキャッシュ可能 (オプション)
* 上級者向けに、プロンプトとトークン数をカスタマイズして必要な情報に合わせることが可能
* 追加の質問や、画像の追加添付が可能
* Markdown のレンダリングにより、構造化された情報に簡単にアクセス可能 (「結果をブラウズ可能なダイアログで開く」設定を有効にし、プロンプトの末尾に「Markdown で回答してください」などを加えてください)

## 利用場面

このプロジェクトには、主に次のような動機がありました。

NVDA には、標準で光学文字認識 (OCR) の機能があり、これは非常に画期的です。画像や PDF ドキュメントからテキストを取り出したい場合は、OCR が適しています。

しかし、OCR が解析できるのは、テキストである*可能性がある*データだけです。画像に含まれる文脈、物体、関係性までは扱えません。ところがインターネットには、そのような画像があふれています。ロゴ、人物写真、ミーム、アイコン、チャート、図、棒グラフや折れ線グラフなど、挙げればきりがありません。どこにでもありますが、多くはスクリーンリーダーの利用者が理解できる形式ではありません。
これまでは、コンテンツの作成者が代替テキストを提供してくれることに頼り続けてきました。それは今後も欠かせませんが、高い品質が当たり前ではなく例外であるという現実を変えるのは困難です。

今では、可能性はほぼ無限に広がっています。たとえば、次のようなことができます。

* デスクトップや特定のウィンドウを視覚化し、他の人に教えるときにアイコンの配置を把握する
* 音声だけでは不十分なとき、または音声が使えないときに、ゲームや仮想マシンなどの状態について詳しい情報を得る
* グラフに何が表示されているかを調べる
* Zoom や Microsoft Teams のスクリーンショットや画面共有の内容を理解する
* 対応モデルに、アクセスしにくいアプリの操作や、前面のウィンドウでの作業を手伝ってもらう
* 動画を録画したりオンライン会議に参加したりする前に、顔がカメラにはっきり向いているか、背景が プロフェッショナルな印象かを確認する

## モデル

* [OpenRouter](https://openrouter.ai/models): 1 つのアカウントで無料モデルと有料モデルを利用できます。[OpenRouter による無料の説明](#openrouter-による無料の説明)を参照してください。
* [Claude Code](https://code.claude.com/docs/en/overview): お使いのコンピューターの Claude Code にある Claude のログインを使用します。API キーは不要です。Haiku、Sonnet、Opus を含みます。[Claude Code のログインを使う](#claude-code-のログインを使う)を参照してください。
* [OpenAI GPT モデル](https://platform.openai.com/docs/models): OpenAI の API キーが必要です。GPT-5.4 ファミリー (5.4 と 5.4 mini)、GPT-5.5 ファミリー (5.5 と 5.5 pro)、GPT-6 ファミリー (6 Astra と 6 Luna)、GPT-6.1 ファミリー (6.1 Sol と 6.1 Terra) を含みます。コンピューター操作は、GPT-5.4、GPT-5.5、GPT-6、GPT-6.1 の各ファミリーが対応しています。
* [Google Gemini](https://deepmind.google/models/gemini/): 2.5 Flash、2.5 Flash-Lite、2.5 Pro、3.1 Flash-Lite、3.1 Pro Preview、3.5 Flash、3.5 Flash-Lite、3.6 Flash、3.7 Flash、3.8 Flash、4 Hydrogen、4 Argon、4 Carbon の各モデルを含みます。
* [Anthropic Claude](https://docs.anthropic.com/claude/docs/vision): Claude 4.5 (Sonnet、Opus)、4.6 (Sonnet、Opus)、4.7 Opus、4.8 Opus、5 (Sonnet、Opus、Fable)、5.1 Fable、5.2 Fable、5.5 (Haiku、Sonnet、Opus) を含みます。これらはすべてコンピューター操作に対応しています。
* [Mistral Large 4](https://docs.mistral.ai/models/mistral-large-4-0)
* [xAI Grok](https://docs.x.ai/developers/models): Grok 4.20 (non-reasoning)、4.3、4.5、4.6、4.7 を含みます。
* [Kimi](https://platform.kimi.ai/docs/guide/use-kimi-vision-model): Moonshot AI のマルチモーダルモデルで、Kimi K3 と Kimi K2.6 を含みます。
* vivo BlueLM Vision: vivo のマルチモーダルモデルです。無料の NVDA-CN アカウントを通じて利用します。後述の設定手順を参照してください。
* [Datalab Chandra 2](https://github.com/datalab-to/chandra): Datalab が提供する最先端のビジョンおよび OCR モデルで、複雑なドキュメントレイアウト、表、フォーム、手書き文字、チャート、数式を得意とします。Datalab のマネージドクラウド API ([datalab.to](https://www.datalab.to)) と、vLLM によるセルフホスト (`chandra_vllm` または OpenAI 互換の `/v1` エンドポイントを使用) に対応しています。
* [Ollama (不安定)](https://ollama.com/)
* [llama.cpp (非常に不安定で、お使いのハードウェアによっては低速です。llava-v1.5/1.6、BakLLaVA、Obsidian、MobileVLM 1.7B/3B モデルで動作を確認しています)](https://github.com/ggerganov/llama.cpp)
* [LiteLLM Proxy](https://docs.litellm.ai/docs/proxy/quick_start): 統合されたプロキシサーバーを通じて、複数の AI モデルを利用できます。LiteLLM プロキシサーバーの URL が必要です。API キーは、プロキシの設定によっては必要になります。モデルの設定ダイアログには「LiteLLM Proxy」と表示されます。動的なモデル選択と追加の質問に対応しています。すべての形式 (PNG、JPEG、WEBP、GIF) に対応しています。
* [Seer](https://github.com/recursia-lab/Seer): Seer デーモンを通じて、PaliGemma2 をローカルで実行します。API キーもインターネット接続も不要です。注意: これはキャプション生成専用のモデルです。プロンプトと追加の質問には対応していません。

これらを使えるようにするには、以下の手順に従ってください。

## はじめに

[こちらのリンク](https://github.com/cartertemm/AI-content-describer/releases/latest/)から、アドオンの最新版をダウンロードします。NVDA がインストールされているコンピューターでファイルを開き、画面の指示に従ってインストールしてください。

アドオンを入れて初めて NVDA を起動すると、追加のライブラリをダウンロードするかどうかを尋ねられます。詳しくは、このドキュメントの 「依存ライブラリ」セクションを参照してください。

最も手軽な始め方は、次のセクションで説明する OpenRouter へのサインインです。すでに Claude Code を使っている場合は、代わりに Claude のログインを使えます。[Claude Code のログインを使う](#claude-code-のログインを使う)を参照してください。他のプロバイダーを使うには、以下にある各プロバイダーの手順に従って API キーを取得してください。

### OpenRouter による無料の説明

無料のプロバイダーの中には、お客様の画像やプロンプトを AI の学習に使うものがあります。また、スクリーンショットには個人情報が含まれることがあります。プライベートな内容を説明させる前に、[OpenRouter のプライバシー設定](https://openrouter.ai/settings/privacy)を確認してください。この文書を書いた時点 (2026 年 11 月 30 日) では、無料モデルのプロバイダーによる学習は、初期設定でオンになっています。この初期設定は変わる可能性があるため、必ずご自身の設定を確認してください。オフにすると、利用できる無料モデルが減ったり、モデルが混み合っているときにリクエストが失敗したりする場合があります。詳しくは、[Provider Logging](https://openrouter.ai/docs/guides/privacy/provider-logging)を参照してください。

サインインするには、次の手順に従います。

1. NVDA の設定を開き、AI Content Describer カテゴリを選んで、モデルの管理を押します。
2. OpenRouter を選び、OpenRouter にサインインを押します。
3. プライバシーに関する通知を読み、OK を押します。ブラウザーで OpenRouter のウェブサイトが開きます。
4. サインインするかアカウントを作成し、Authorize を選びます。このページでは、キーの利用上限額や有効期限を設定できます。
5. NVDA に戻ります。NVDA が「Signed in to OpenRouter.」と読み上げます。キーは自動的に保存されます。
6. 別のモデルが選択されている場合は、NVDA+shift+i を押し、モデルのサブメニューを開いて、OpenRouter を選びます。

無料モデルは、1 分あたり 20 リクエスト、1 日あたり 50 リクエストまで利用できます。10 米ドル以上の OpenRouter クレジットを購入している場合、1 日の上限は 1000 になります。OpenRouter は、これらの上限を変更することがあります。

初期設定では、OpenRouter がリクエストごとに無料モデルを選びます。自分でモデルを選ぶには、OpenRouter の設定で「List models」を押します。リストの先頭には無料モデルが表示されます。リストには有料モデルも含まれます。モデルを選ぶ前に、[OpenRouter のウェブサイトで料金](https://openrouter.ai/models)をいつでも確認できます。有料モデルを使うと、OpenRouter はお客様のアカウントに課金します。

すでに OpenRouter のキーを持っている場合は、API キーのフィールドに貼り付けて OK を押してください。サインインする必要はありません。

クレジットが足りずに有料のリクエストが失敗する場合は、OpenRouter の設定で最大トークン数を下げるか、アカウントにクレジットを追加してください。

### Claude Code のログインを使う

Claude Code がお使いのコンピューターにインストールされていれば、アドオンは Claude Code ですでに使っている Claude のログインで画像を説明できます。API キーは不要です。

画像とメッセージは、Claude Code に設定されている AI サービスにオンラインで送信されます。使用量は、お使いの Claude プランの上限に含まれます。環境に `ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN`、または別のプロバイダーを選択する変数 (`CLAUDE_CODE_USE_BEDROCK` や `CLAUDE_CODE_USE_VERTEX` など) が設定されている場合、Claude Code はお使いのプランの代わりにそれらを使うため、別のアカウントに課金される可能性があります。その場合、アドオンは最初のリクエストを送信する前に確認し、これらの変数が変わったときにも再度確認します。

アドオンが Claude のログイン情報を読み取ったり保存したりすることはありません。

設定するには、次の手順に従います。

1. ネイティブインストーラーで [Claude Code をインストール](https://code.claude.com/docs/en/setup)します。アドオンは `claude.exe` を実行しますが、npm でインストールした場合は含まれていないことがあります。
2. ターミナルを開き、`claude` を実行してサインインします。この操作は 1 回だけ必要です。
3. NVDA の設定を開き、AI Content Describer カテゴリを選んで、モデルの管理を押します。
4. Local Claude CLI (uses your own login) を選び、Haiku、Sonnet、Opus のいずれかを選びます。初期設定は Sonnet です。Sonnet と Opus では、effort (思考の度合い) のレベルも選べます。effort を高くすると、より丁寧な回答が得られますが、時間がかかり、プランの上限もより多く消費します。Haiku は effort に対応していません。
5. アドオンが Claude Code を見つけられない場合は、Claude Code のパスのフィールドに `claude.exe` のフルパスを入力します。それ以外の場合は、空のままにします。
6. OK を押します。続けて NVDA+shift+i を押し、モデルのサブメニューを開いて、Local Claude CLI (uses your own login) を選びます。

### どのモデルを使えばよいですか?

以前は、最も安価なものや品質が最も高いものをお勧めしていましたが、状況の変化があまりに速く、最新の状態を保つことができません。

簡単に言うと、最先端のモデルの多くは、日常的な用途のほとんどで十分に正確になっています。そのため、慣れているプロバイダーを選んでください。

多くの方は、精度とコストのバランスを取りたいと考えます。[LLM arena leaderboard](https://lmarena.ai/leaderboard) (特にビジョンカテゴリ) は正確さを測定しており、[LLM pricing calculator](https://www.llm-prices.com/) は料金の概要を示しています。

コンピューター操作を使いたい場合は、上に挙げた対応する OpenAI または Anthropic のモデルか、Claude Code のログイン経由の Sonnet または Opus を選んでください。コンピューター操作は、OpenRouter では利用できません。

### Open-AI の API キーの取得方法:

1. [open-AI の API キーのページ](https://platform.openai.com/account/api-keys)にアクセスします。
2. アカウントがない場合は作成します。ある場合はログインします。
3. API キーのページで、新しいシークレットキーの作成をクリックします。キーをクリップボードにコピーします。
4. アカウントに、少なくとも 1 ドルを入金します。
5. NVDA の設定ダイアログで AI Content Describer カテゴリまで移動し、「モデルの管理 (alt+m)」を選びます。プロバイダーとして OpenAI のモデル (たとえば「GPT-6.1 Sol」) のいずれかを選び、API キーのフィールドに Tab で移動して、生成したキーをここに貼り付けます。

この文書を書いた時点では、Open-AI は新規の開発者アカウントに、3 か月間使えるクレジットを付与しています。この期間を過ぎるとクレジットは失効し、その後はクレジットを購入する必要があります。通常の使い方であれば、月額 5.00 ドルを超えることはまずありません。参考までに、このアドオンの初期バージョンは、1 ドル弱の費用で開発されました。OpenAI のアカウントにログインして「usage」をクリックすれば、いつでも利用状況を確認できます。

### Google の API キーの取得方法

1. まず、[Google Cloud コンソール](https://console.cloud.google.com/projectcreate)で、Google ワークスペースのプロジェクトを作成します。Google アカウントにログインしていることを確認してください。
2. 4 文字以上 30 文字以内の名前を付けます。たとえば「Gemini」や「NVDA add-on」です。
3. [Google AI Studio の API キーのページ](https://makersuite.google.com/app/apikey)に移動します。
4. 「create API key」をクリックします。
5. NVDA の設定ダイアログで AI Content Describer カテゴリまで移動し、「モデルの管理 (alt+m)」を選びます。プロバイダーとして「Google Gemini」を選び、API キーのフィールドに Tab で移動して、生成したキーをここに貼り付けます。

### Anthropic の API キーの取得方法

1. [Anthropic コンソール](https://console.anthropic.com/login)にログインします。
2. プロフィール、API keys の順にクリックします。
3. Create Key をクリックします。
4. キーの名前 (たとえば「AIContentDescriber」) を入力し、「Create Key」をクリックして、表示された値をコピーします。この値を、NVDA の設定ダイアログの AI Content Describer カテゴリ、モデルの管理、任意の Claude モデル (たとえば「Claude 5 Sonnet」) にある API キーのフィールドに貼り付けます。
5. まだの場合は、[Anthropic のプランのページ](https://console.anthropic.com/settings/plans)で、少なくとも 5 ドル分のクレジットを購入します。

### Mistral の API キーの取得方法

1. [MistralAI のログインページ](https://auth.mistral.ai/ui/login)から、MistralAI のアカウントにサインインするか、新規に作成します。
2. 初めてアカウントを作成する場合やログインする場合は、画面の指示に従ってワークスペースを追加し、名前を入力して利用規約に同意します。
3. ログインしたら、メニューから「API keys」を選びます。
4. 「create a new key」をクリックし、キーをクリップボードにコピーします。この値を、NVDA の設定ダイアログの AI Content Describer カテゴリ、モデルの管理、Mistral Large 4 にある API キーのフィールドに貼り付けます。
5. 必要な場合は、アカウントに入金します。

### Kimi (Moonshot AI) の API キーの取得方法

1. [Kimi 開発者プラットフォーム](https://platform.kimi.ai/)でアカウントにサインインするか、新規に作成します。
2. ログインしたら、コンソールの API keys セクションを開き、新しいキーを作成します。
3. キーをクリップボードにコピーします。この値を、NVDA の設定ダイアログの AI Content Describer カテゴリ、モデルの管理、Kimi K3 (または別の Kimi モデル) にある API キーのフィールドに貼り付けます。
4. 必要な場合は、アカウントに入金します。


### NVDA-CN 経由で VIVO BlueLM Vision モデルを有効にする

このサービスは、VIVO (vivo.com.cn) と NVDA 中国語コミュニティ (NVDACN) の提携により、無料で提供されています。高品質なマルチモーダル認識を提供し、特に初めての方を含むすべての利用者にお勧めのモデルです。

このモデルを使うために必要なのは、無料の NVDA-CN アカウントだけです。

1.  アカウントを作成する: NVDA-CN の登録ページ [https://nvdacn.com/admin/register.php](https://nvdacn.com/admin/register.php) にアクセスします。
    * **注意**: このページは現在、中国語で表示されます。ブラウザーの組み込み翻訳機能を使って、フォームに入力することをお勧めします。
    * ユーザー名、パスワード、有効なメールアドレスの入力を求められます。パスワードの自動再設定はまだ実装されていないため、パスワードは安全に保管してください。
2.  メールアドレスを確認する: 受信トレイに届く確認メールを開き、メール内のリンクをクリックしてアカウントを有効にします。
3.  アドオンを設定する:
    * NVDA の設定ダイアログを開き、「AI Content Describer」カテゴリに移動します。
    * 「モデルの管理」ボタンを選びます。
    * プロバイダーの一覧から、「vivo BlueLM Vision (NVDA-CN)」を選びます。
    * NVDA-CN のユーザー名とパスワードを、対応するフィールドに入力します。
    * OK をクリックして、認証情報を保存します。

これで VIVO モデルを使う準備が整いました。アカウントに関する問題がある場合は、`support@nvdacn.com` で NVDA-CN チームに問い合わせることができます。


### Ollama のセットアップ

現時点では、ローカル環境での利用に最もお勧めの選択肢です。

Ollama との連携は llama.cpp よりも広くテストされていますが、API を呼び出す方法に比べると安定性は低く、構成によっては、必要なスペックを満たさないマシンでのクラッシュを含め、おかしな動作をすることが知られています。
最初に試すときは、念のため、先に進む前に、すべてのドキュメントと重要なデータを保存してください。

まず、コマンドラインインターフェースを使って、使いたいビジョン対応モデルとやり取りできることを確認します。手順は次のとおりです。

1. [Ollama のダウンロード](https://ollama.com/download)ページから、Windows 用の Ollama セットアップファイルをダウンロードします。
2. このセットアップファイルを実行します。お使いのマシンに必要な依存関係は、自動的に取得されます。
3. 使いたいモデルを探します。一覧は、ollama.com の models、vision で確認できます。[こちらから直接](https://ollama.com/search?c=vision)開くこともできます。
4. コマンドプロンプトを開き、`ollama run [model_name]` と入力して、このモデルをダウンロードして起動します。"[model_name]" の部分は、手順 3 で選んだモデルの名前に置き換えてください。たとえば、`ollama run llama3.2-vision` です。
5. 処理が正常に完了すると、対話型のシェルが開きます。ここで質問を入力すると、モデルから回答が返ってきます。ローカルで動く (機能が限られた) ChatGPT のようなものです。何か (何でも構いません) 質問して動作を確認してから、"/bye" と入力してこの画面を終了します。
6. コンソールウィンドウに戻り、`ollama list` と入力します。1 列目に、「llama3.2-vision:latest」のような名前が表示されます。
7. AI Content Describer の設定、モデルの管理、Ollama の順に移動します。モデル名のフィールドにこの値を入力し、OK、OK の順にクリックします。これで準備は完了です。モデルのサブメニューで Ollama に切り替えると、しばらくして動作するはずです。

### llama.cpp のセットアップ

このプロバイダーは、現時点では不具合が多く、結果は環境によって異なります。ローカルでセルフホストのモデルを実行することに関心があり、そのためのハードウェアを持っている上級者だけが試すようにしてください。

1. llama.cpp をダウンロードします。この文書を書いた時点では、この[プルリクエスト](https://github.com/ggerganov/llama.cpp/pull/5882)でマルチモーダル機能が削除されているため、[この機能に対応している最後のバージョン](https://github.com/ggerganov/llama.cpp/releases/tag/b2356)を使う必要があります。
CUDA に対応した Nvidia のグラフィックスアダプターを使っている場合は、次のビルド済みバイナリをダウンロードしてください。
[llama-b2356-bin-win-cublas-cu12.2.0-x64.zip](https://github.com/ggerganov/llama.cpp/releases/download/b2356/llama-b2356-bin-win-cublas-cu12.2.0-x64.zip) と [cudart-llama-bin-win-cu12.2.0-x64.zip](https://github.com/ggerganov/llama.cpp/releases/download/b2356/cudart-llama-bin-win-cu12.2.0-x64.zip)
他のグラフィックスアダプターを使う場合の手順は、この文書の対象外ですが、llama.cpp の readme に記載されています。
2. この 2 つのファイルを、同じフォルダーに展開します。
3. Huggingface から、使いたいモデルの量子化形式のファイルを探します。LLaVA 1.6 Vicuna 7B の場合は、[llava-v1.6-vicuna-7b.Q4_K_M.gguf](https://huggingface.co/cjpais/llava-v1.6-vicuna-7b-gguf/blob/main/llava-v1.6-vicuna-7b.Q4_K_M.gguf) と [mmproj-model-f16.gguf](https://huggingface.co/cjpais/llava-v1.6-vicuna-7b-gguf/blob/main/mmproj-model-f16.gguf) です。
4. これらのファイルを、llama.cpp の他のバイナリがあるフォルダーに置きます。
5. コマンドプロンプトから、llava.cpp のサーバーバイナリを実行します。モデルとマルチモーダルプロジェクターの .gguf ファイルを、次のように指定します。
```
server.exe -m llava-v1.6-vicuna-7b.Q4_K_M.gguf --mmproj mmproj-model-f16.gguf
```
6. NVDA の設定ダイアログで AI Content Describer カテゴリまで移動し、「モデルの管理 (alt+m)」を選びます。プロバイダーとして「llama.cpp」を選び、ベース URL のフィールドに Tab で移動して、コンソールに表示されたエンドポイントを入力します (初期値は "http://localhost:8080" です)。
7. 別の方法として、これらの手順の一部を省き、ローカルのマシンより高性能なリモートサーバーで llama.cpp を実行して、そのエンドポイントを入力することもできます。

### LiteLLM Proxy のセットアップ

LiteLLM Proxy は、1 つのエンドポイントを通じて複数の AI モデルを利用できる統合インターフェースを提供します。モデルの管理が簡単になり、プロバイダーの切り替えも容易になります。

1. [LiteLLM プロキシのドキュメント](https://docs.litellm.ai/docs/proxy/quick_start)に従って、LiteLLM プロキシサーバーを設定します。プロキシは、ローカルで実行することも、リモートサーバーを使うこともできます。
2. ローカルで実行する場合、最も手軽な始め方は次のとおりです。
```
pip install 'litellm[proxy]'
litellm --model gpt-4o
```
これにより、`http://localhost:4000` でプロキシサーバーが起動し、リクエストが OpenAI の GPT-4o に転送されます。
3. 本番環境で使う場合は、`config.yaml` ファイルを作成して、複数のモデルと認証を設定します。詳しくは、[LiteLLM の設定ガイド](https://docs.litellm.ai/docs/proxy/configs)を参照してください。
4. NVDA の設定ダイアログで AI Content Describer カテゴリまで移動し、「モデルの管理 (alt+m)」を選びます。プロバイダーとして「LiteLLM Proxy」を選びます。
5. ベース URL のフィールドに、プロキシサーバーの URL を入力します (ローカルの場合は "http://localhost:4000"、リモートの場合はそのサーバーの URL です)。
6. プロキシで認証が必要な場合は、API キーのフィールドに API キーを入力します。不要な場合は、空のままにします。
7. 「List models」ボタンをクリックして、プロキシから利用可能なモデルを取得し、ドロップダウンから使いたいモデルを選びます。
8. プロンプト、最大トークン数、タイムアウトなど、その他の設定を必要に応じて調整し、OK をクリックします。

注意: 利用できるモデルとその機能は、LiteLLM プロキシの設定によって異なります。画像の説明を行うには、プロキシにビジョン対応のモデルが設定されていることを確認してください。

### Seer のセットアップ

Seer は、API キーやクラウド接続なしで、お使いのマシン上で PaliGemma2 を実行します。これはキャプション生成専用のモデルであり、プロンプトと追加の質問には対応していません。

1. [Seer デーモン](https://github.com/recursia-lab/Seer)をインストールします。Windows 用 (.bat) と Linux/macOS 用 (.sh) に、1 つのコマンドで実行できるインストーラーが用意されています。
2. NVDA の設定ダイアログで AI Content Describer カテゴリに移動し、「モデルの管理 (alt+m)」を選んで、「Seer (requires installation)」を選びます。
3. ベース URL の初期値は `http://127.0.0.1:11435` です。デーモンのポートを変更していない限り、そのままにしてください。
4. OK をクリックします。説明を実行する前に、デーモンが動作している必要があります。

### Datalab Chandra 2 のセットアップ

Datalab Chandra 2 は、最先端のドキュメント解析および OCR モデルで、複雑なレイアウト、表、フォーム、手書き文字、チャート、数式を得意とします。Datalab のマネージドクラウド API、オンプレミスのコンテナー、またはセルフホストの vLLM インスタンスを通じて利用できます。

#### オプション A: Datalab のクラウド API を使う (お勧め)
1. [datalab.to](https://www.datalab.to) でアカウントに登録します。新しいアカウントには、無料の試用クレジットが付与されます。
2. [API キーのページ](https://www.datalab.to/app/keys)にアクセスし、API キーを生成します。
3. NVDA の設定ダイアログで AI Content Describer カテゴリに移動し、「モデルの管理 (alt+m)」を選んで、「Datalab Chandra 2」を選びます。
4. 「API キー」のフィールドに、API キーを入力します。
5. ベース URL は、初期設定で `https://www.datalab.to/api/v1/convert` になっています。必要に応じて、処理モード (`fast`、`balanced`、`accurate`) を調整できます。
6. OK をクリックします。これで、AI Content Describer のメニューでこのモデルを選べるようになります。

#### オプション B: vLLM によるセルフホスト
1. Chandra 2 を使って、ローカルの vLLM サーバーを起動します (たとえば、`chandra_vllm` または `vllm serve datalab-to/chandra-ocr-2` を使います)。初期設定では、サーバーは `http://localhost:8000/v1` で動作します。
2. NVDA の設定、AI Content Describer、モデルの管理、「Datalab Chandra 2」の順に移動し、「ベース URL」のフィールドに、ローカルのエンドポイント (たとえば `http://localhost:8000/v1`) を入力します。
3. 初期値 (`datalab-to/chandra-ocr-2`) と異なる場合は、モデル名を設定します。API キーは空のままにします (認証が有効な場合は、ベアラートークンを入力します)。そして、OK をクリックします。

## 使い方

初期設定では、6 つのホットキーが割り当てられています。

* NVDA+shift+i: メニューを表示します。現在のフォーカス、ナビゲーターオブジェクト、物理カメラ、画面全体のどれを説明するか、または AI でコンピューターを操作するかを選べます。
* NVDA+shift+u: 現在のナビゲーターオブジェクトの内容を、AI で説明します。
* NVDA+shift+y: クリップボードにある画像 (または画像へのファイルパス) を、AI で説明します。
* NVDA+shift+j: 選択したカメラのフレーム内での、顔の位置を説明します。複数のカメラが接続されている場合は、AI Content Describer のメニュー (NVDA+shift+i) の顔検出サブメニューにある「カメラを選択」で、使いたいカメラを選んでください。
* NVDA+alt+c: AI との会話ダイアログを開き、追加の質問をします。
* NVDA+control+shift+p: 実行中のコンピューター操作のセッションを、一時停止または再開します。

次の 7 つのジェスチャーは、割り当てられていません。

* 現在フォーカスされている項目の内容を、AI で説明します。
* スクリーンショットを撮り、AI で説明します。
* 選択したカメラで写真を撮り、AI で説明します。
* 実行中のコンピューター操作のセッションを、キャンセルします。
* 現在のフォーカスオブジェクトのスクリーンショットを撮り、クリップボードにコピーします。
* 現在のナビゲーターオブジェクトのスクリーンショットを撮り、クリップボードにコピーします。
* 画面全体のスクリーンショットを撮り、クリップボードにコピーします。

3 つのコピーのコマンドは、NVDA+shift+i のメニューにある「画像をクリップボードにコピー」サブメニューにもあります。これらのコマンドは、AI サービスには何も送信しません。キャプチャを Be My AI など、このアドオンが対応していない他のアプリに貼り付けるときに使ってください。コピーすると、クリップボードにあった内容は置き換えられます。

これらのジェスチャーは、入力ジェスチャーのダイアログからいつでも自由にカスタマイズできます。

### 説明について質問する

AI から返ってきた応答が、十分でないことがあります。たとえば、画像の品質が低い、内容が不完全、不要な詳細が含まれているといった場合です。特定の部分だけに絞りたい場合や、文脈を失わずにもっときれいな写真を撮り直したい場合もあるでしょう。
説明を受け取った後で、NVDA+alt+c を押すか、AI Content Describer のコンテキストメニュー (NVDA+shift+i) から「直前の説明について質問する」を選びます。初期設定では、フォーカスはメッセージのフィールドに置かれます。
画像を追加するには、会話のウィンドウを開いたまま、通常どおりアドオンを使ってください。写真を撮ると (カメラ、システムコントロール、スクリーンショットなど、方法は問いません)、現在のセッションに添付するか、新しいセッションを開始するかを尋ねられます。

### コンピューター操作

コンピューター操作を使うと、作業内容を伝えた後で、AI Content Describer がアクティブなアプリケーションをマウスとキーボードで操作します。手動では難しい、またはアクセスできない作業の助けになります。

この機能は、AI モデルにコンピューターの制御を任せるため、慎重に使ってください。アドオンは、開始前に同意を求め、操作を実行するたびに内容を報告し、リスクのある操作の前には確認を求めます。実行された内容の責任は利用者にあります。セッションを監視し、機密性の高い作業や、元に戻すのが難しい作業には使わないでください。

コンピューター操作は、`NVDA+Control+Shift+P` でいつでも一時停止または再開できます。一時停止中は、再開するまで、アドオンは次の操作に進みません。

アドオンは、操作の状態をビープ音で知らせます。高いビープ音は、モデルが操作を開始した、または再開したことを意味します。低いビープ音は、操作が一時停止したことを意味します。利用者が一時停止した場合と、モデルが入力を必要としている場合があります。短く低いエラーのビープ音は、API エラーのためにセッションが停止したことを意味します。

操作のセッション中、モデルは入力を送る前に、これから行う内容を読み上げます。その読み上げが終わるまでは何も実行されません。ただし、`Control` を押して読み上げを中断すると、操作がすぐに続行されます。

モデルが操作の完了方法に迷った場合、追加の情報が必要な場合、またはそれ以外の理由で利用者に判断を戻した場合、セッションは一時停止し、コンピューター操作のダイアログが前面に表示されます。そこに追加のメッセージを入力すると会話を続けられます。ダイアログを閉じると、セッションが停止します。

この機能は、コンピューター操作ツールを提供するモデルでのみ動作します。対応するのは、GPT-5.4、GPT-5.4 mini、GPT-5.5、GPT-5.5 pro、GPT-6 Astra、GPT-6.1 Sol、GPT-6.1 Terra、GPT-6 Luna、Claude 4.5 Sonnet、Claude 4.5 Opus、Claude 4.6 Sonnet、Claude 4.6 Opus、Claude 4.7 Opus、Claude 4.8 Opus、Claude 5 Sonnet、Claude 5 Opus、Claude 5 Fable、Claude 5.1 Fable、Claude 5.2 Fable、Claude 5.5 Haiku、Claude 5.5 Sonnet、Claude 5.5 Opus、および Claude Code のログイン経由の Sonnet と Opus です (上記を参照)。それ以外のモデルでも画像の説明はできますが、コンピューター操作に必要な、構造化されたマウスとキーボードの操作は提供されません。

Claude Code のログイン経由でコンピューター操作を使う場合、精度の問題があるため、Haiku は使えません。

コンピューター操作を使うには、次の手順に従います。

1. 対応するモデルを設定して選択します。
2. モデルに操作させたいアプリケーションまたはウィンドウを開きます。
3. `NVDA+shift+i` を押し、「コンピューターを操作...」を選びます。
4. 実行したい作業を入力し、送信を押します。
5. 同意の確認画面を読みます。セッションを許可する場合は、操作を監視し、リスクのある操作の確認画面では、承認またはキャンセルを選びます。

注意: この機能はベータ版として扱ってください。現在、実装の堅牢化に取り組んでいます。

## 依存ライブラリ

このアドオンに必要なライブラリの一部は、サイズが大きすぎるため、アドオンのパッケージに含まれていません。アドオンをインストールして初めて NVDA を起動すると、これらをダウンロードするかどうかを尋ねられます。「はい」を選び、ダウンロードが終わるまで待つと、NVDA が再起動します。

ダウンロードされるのは、NVDA のバージョンに応じて約 35 MB から 70 MB の zip ファイルです。このリポジトリの [libs-release](https://github.com/cartertemm/AI-content-describer/releases/tag/libs-release) ページから取得します。GitHub に接続できない場合、アドオンは、NVDA 中国語コミュニティが提供するミラーを試すことを提案します。

この zip には、次のものが含まれています。

* [NumPy](https://numpy.org/): 配列の数値計算ライブラリです。OpenCV に必要です。
* [OpenCV](https://opencv.org/) (`cv2`): 顔検出機能のために、ウェブカメラの画像から顔を見つけます。
* [Pillow](https://python-pillow.org/) (`PIL`): スクリーンショットを撮り、AI モデルが読み取れる画像に変換します。
* [Markdown](https://python-markdown.github.io/): 見出し、リスト、表などの書式を付けて、説明を表示します。
* [pygrabber](https://github.com/andreaschiavinato/python_grabber): お使いのコンピューターのウェブカメラを一覧表示します。
* NVDA に含まれていない、Python 標準ライブラリのいくつかのモジュール (`html`、`xml`、`pathlib`、`secrets`、`_markupbase`)。上記のライブラリが、これらを必要とします。

ファイルは、`aic-py-` の後に NVDA の Python のバージョンを付けた名前のフォルダー (たとえば `aic-py-3.13`) に保存されます。このフォルダーは、NVDA のユーザー設定フォルダー (通常は `%APPDATA%\nvda`) にあります。Python のバージョンごとに別のフォルダーが作られます。つまり、NVDA の新しいリリースで Python のバージョンが変わると、アドオンはライブラリを再度ダウンロードします。アドオンをアンインストールすると、NVDA が現在使っている Python のバージョン用のフォルダーが削除されます。

ダウンロードがうまくいかない場合は、ライブラリを自分でインストールできます。libs-release ページから `aic-py-3.13.zip` (またはお使いの NVDA の Python のバージョンに対応するファイル) をダウンロードし、NVDA のユーザー設定フォルダーに展開して、NVDA を再起動してください。

## アドオンのビルド

ソースからアドオンのパッケージを作成するには、次のものが必要です。

* Python ディストリビューション (3.7 以降を推奨します)。Windows 用のインストーラーは、[Python のウェブサイト](https://www.python.org)で入手できます。現時点では、NVDA のソースコードと同梱のサードパーティ製モジュールを準備するために、32 ビット版の Python 3.7 が必要です。
* Scons - [ウェブサイト](https://www.scons.org/) - バージョン 4.3.0 以降。PIP でインストールできます。`pip install scons`
* Markdown 3.3.0 以降。`pip install markdown`

次に、お好みのターミナルを開きます。

```
git clone https://github.com/cartertemm/AI-content-describer.git
cd AI-content-describer
scons
```

`scons` コマンドの実行が終わると、このリポジトリのルートに *.nvda-addon ファイルが作成されます。このファイルは、テストやリリースにそのまま使えます。

翻訳が必要な文字列を追加した場合は、次のように .pot ファイルを必ず再生成してください。

```
scons pot
```

## 翻訳するには

Windows のマシンで、次の手順に従います。

* [poedit](https://poedit.net/) をダウンロードします。このソフトウェアを使って、各メッセージを英語から翻訳します。
* すべての文字列が入った .pot ファイルを、[こちら](https://raw.githubusercontent.com/cartertemm/AI-content-describer/main/AIContentDescriber.pot)からダウンロードします。
* ダウンロードしたファイルを poedit で開きます。表示されたウィンドウで「新しい翻訳を作成」をクリックし、翻訳先の言語を選びます。
* 原文の内容を翻訳先の言語に変換し、翻訳のフィールドに貼り付けていきます。さらに詳しい情報が必要な場合は、リスト項目を右クリックし、「コードの出現箇所」を選んで、1 行上にある「# Translators: 」で始まるコメントを読んでください。これらのコメントは、.pot ファイルにもまとめて記載されています。
* 完了したら、ファイル、保存の順にクリックするか、ctrl+s を押して、新しい .mo ファイルと .po ファイルの保存先を選びます。これらのファイルを、私にメールで送るか、プルリクエストに添付してください。
* readme.md (この文書) の内容も翻訳し、一緒に添付してください。

## コントリビューション

どの貢献もありがたく受け付けており、貢献者として名前を記載します。
次の方々が、このアドオンの開発に携わっています。

* [Cary Rowen](https://github.com/cary-rowen): 依存ライブラリのミラーリングにより、中国のユーザーがアドオンを使えるようにしました。Vivo Blue プロバイダーのサポートも追加しました
* [Mazen](https://github.com/mzanm): Markdown の実装、その他のコード提供
* [Kostenkov-2021](https://github.com/Kostenkov-2021): ロシア語翻訳
* [Nidza07](https://github.com/nidza07): セルビア語翻訳
* [Heorhii Halas](nvda.translation.uk@gmail.com) と [George-br](https://github.com/George-br): ウクライナ語翻訳
* [Umut Korkmaz](umutkork@gmail.com): トルコ語翻訳
* [Platinum_Hikari](urbain_onces.0r@icloud.com): フランス語翻訳
* [Lukas](https://4sensegaming.cz): チェコ語翻訳
* [Michaela](https://technologiebezzraku.sk): スロバキア語翻訳
* [loginerror](https://github.com/theloginerror): ポーランド語翻訳

問題が発生した場合は、[課題トラッカー](https://github.com/cartertemm/AI-content-describer/issues)に報告してください。

新機能の提案がある場合も、チケットを作成してください。実装について相談しましょう。関連する課題のないプルリクエストもレビューしますが、全員にとって時間がかかる可能性が高くなります。特に、修正や新機能が提案とは異なる形で動作する必要があると私が判断した場合は、その傾向が強まります。

翻訳は大歓迎です。この強力な技術を使える人が増えるほど、よいことです。

GitHub をお持ちでない場合や、使いたくない場合は、[メールを送る](mailto:carter@ctemm.me)こともできます。carter (at) ctemm (dot) me です。

ご協力ありがとうございます。
