# post-tool(動画作成から投稿準備まで)

元ネタ: https://x.com/0y2t4/status/2136018570249117787
(Claude Code + 声 + 映像 + Remotion で動画を作る流れ)

## 流れ
アイデア → 台本(AI) → 声(Windows標準Haruka) → 動画(Remotion) → 承認待ち → 人が承認 → outbox → 人が投稿

## 元ネタとの違い(理由つき)
- ElevenLabs(声)、HeyGen(映像)は有料でキーが要るため使わない。無料のHarukaと、Remotionの文字アニメで代える。
- X への自動投稿は作っていない。X APIが有料で、承認なしの投稿は危ない。承認済みだけ outbox に出る。

## 最初の準備(1回)
    cd remotion
    npm.cmd install
(PowerShellでは npm でなく npm.cmd を使う)

## 使い方(この post-tool フォルダで)
    ..\video-ai-tool\.venv\Scripts\python.exe -m vpost run --idea "ネタ" --id mypost
    ..\video-ai-tool\.venv\Scripts\python.exe -m vpost approve mypost   # 動画を見てから
    ..\video-ai-tool\.venv\Scripts\python.exe -m vpost export mypost    # data\outbox\mypost へ
- 台本を自分で書く時は data\<ID>\script.json を作り、`voice` → `render`。
- `sweep`: 30日たった作業を data\_trash へ(いきなり消さない)。
- テスト: `python -m unittest discover -s tests`

## 守っていること
- AIには道具を渡さない(台本づくりだけ)。キー類の環境変数はAIに渡さない。
- 電話・メール・キーらしい文字は伏せるか止める。
- 承認前は export できない。

## 毎日の自動作成(チャンネル運用)
- `channels\<ID>.json` がチャンネル1つ。テーマ・人物リスト・場面数・目安の長さを書く。増やす時はこれを足すだけ。
- `python -m vpost daily meigen` : 今日の1本を作り、承認待ちにする(同じ人は60日あけて選ぶ)。
- 毎朝7時に `daily_run.cmd`(Windowsのタスク `post-tool-daily-meigen`)が動く。PCが起きている時だけ。ログは `data\daily_meigen.log`。
- 事実確認の係が台本を読み、まちがいを直させる(最大2回)。それでも指摘が残ると `approve` は止まる(`--force` で通せる)。
- 名言は出典が確かなものだけ。あやしければ名言は使わず、行動の話にする。
- 朝に見る: `data\meigen-日付\video.mp4` → `approve` → `export` → 自分で投稿。
- 止める: `schtasks /Delete /TN post-tool-daily-meigen /F`

## YouTube への完全自動投稿
- 1回だけ(チャンネルごと): `python -m vpost yt-auth meigen` → ブラウザで投稿先のチャンネルを選んで許可。鍵は資格情報マネージャーに入る。権限は「動画を上げる」だけ。
- 事前に、Google Cloud で「YouTube Data API v3」を有効にする。サインインで「未確認のアプリ」と出たら、詳細から進む。
- 「テスト」状態だと許可が7日で切れる。毎日動かすなら、OAuth同意画面を「本番」にする(自分だけで使うなら審査なし)。
- `channels\<ID>.json` の `youtube.auto_publish` が true なら、承認なしで公開する。
  - ただし確認係の指摘がある動画は公開せず、承認待ちで止まる。
  - 投稿に失敗した動画は、承認済みで残る。`python -m vpost publish <ID>` で再試行。
- 全部止める: `data\STOP` というファイルを置く(消すと再開)。
- 説明欄には「AIで作った」と必ず入る。
- 1日の投稿本数にはGoogle側の上限がある(標準で約6本)。

## 動画の型(超名言ちゃんねるに合わせた形)
- 題名は「{人物}の名言」。YouTubeの題名と説明の最後に `#short #shorts #名言 #教え`(`title_suffix`)。
- 背景は全画面の画像。白い大きな文字に黒いふち、画面の中ほど。上に黄色の題名。下に画像の出どころ(©と許諾)。
- 場面の順: 〜で知られています → 名言と短い解説を2〜3組 → 今日の私たちへの一言。
- 画像は Wikimedia Commons の「パブリックドメイン / CC0 / CC BY」だけ。ファイル名が検索語と関係ない画像は使わない。見つからない場面は画像なし(濃い青)。説明欄にも画像の出どころを書く。
- AI生成画像は、まだ入れていない(画像生成のキーが要るため)。

## 読み上げのレビュー
1. AIが各場面の「読み(yomi)」を作る(難しい漢字・人名・英語をかな書きにする)。
2. その読みで声を作り、文字起こしAI(Whisper、このPCの中)で聞き取り直す。
3. 読みの形(ひらがな)にそろえて比べる。食いちがう場面は、聞こえた文字をヒントにAIが読みを直し、声を作り直す(最大2回)。
4. 直らない場面は「要確認」になり、自動公開が止まる。
- 数字は比べない(算用数字のまま読ませる)。pykakasi が必要(`pip install pykakasi`)。

## AI生成画像(写真と組み合わせ)
- 人物・場所・作品の場面 → Commons の写真。名言・解説・まとめの場面 → AI生成の情景。写真が見つからない場面もAIで埋める。
- 生成はこのPCのGPUだけで動く(Stable Diffusion XL 1.0、商用利用できる許諾)。外には何も送らない。1枚あたり約45秒、1本で5枚前後。
- 準備(済み): `py -3.12 -m venv .venv-img` → torch(cu126)・diffusers などを入れ、モデル(約7GB)は `~\.cache\huggingface` に保存済み。
- 実在の人物の顔・そっくりな絵は作らない(後ろ姿・風景・物・光だけ。プロンプトの人名は取り除く)。
- 画面の下に「AI生成画像(Stable Diffusion XL)」と出る。YouTubeの説明欄にも書く。
- 生成が失敗したら、その場面は前後の画像を借りる。
- 1本の作成は全体で約7分(声・聞き直し・画像・書き出し)。

## 画像の雰囲気(場面に合わせる)
- AIが動画ごとに絵柄(art_style)を決め、全AI画像で同じにする。例: 幕末・日本史は浮世絵風、近代の科学者はセピアのイラスト、現代の経営者は写真風。
- AI画像の指示(ai_prompt)には、時代・場所・季節/時間帯・物・気分を入れ、その場面の言葉の意味を景色で表す。毎回ちがう構図にする。
- 写真は、主役本人・場所・建物・物だけ。主役以外の人物名の写真(別の人の像など)は使わず、その場面はAI画像にする。

## 絵柄を人物ごとに固定
- `channels\people_meigen.json` の各人物に `art_style`(英語)がある。その人の動画は、毎回この絵柄になる。
- 変えたい時は、その人の `art_style` を書きかえる(空にすると、AIが毎回決める)。
- 新しい人物を足す時も、`art_style` を書く。分野ごとの初期値: 日本史=浮世絵、科学=セピア、政治・人権=モノクロの木炭画、医療・教育=水彩、経営・スポーツ=写真風、など。

## チャンネルを増やす手順(2つめ: hakken「世界を変えた発明と発見」)
1. `channels\<ID>.json` を作る(`hakken.json` をコピーして、テーマ・題名の形・人物リストを変える)。
2. 台本の型を変えたいときは `prompt_file` に、型の文章ファイル(`prompt_hakken.txt` を見本に)を指定する。なければ「名言」の型。
3. 人物(題材)リスト `people_<ID>.json` に、name / field / art_style を書く。
4. YouTube のチャンネルを作り、`python -m vpost yt-auth <ID>` でサインイン(チャンネルごとに1回)。
5. `youtube.auto_publish` を true にする(false のうちは、承認待ちで止まる)。
6. 毎朝の予約: `schtasks /Create /TN post-tool-daily-<ID> /TR "<post-tool>\daily_run.cmd <ID>" /SC DAILY /ST 07:30`(PCの負荷を避けるため、チャンネルごとに30分ずらす)。
- 今ある予約: meigen 7:00 / hakken 7:30。

## 声と1日2本(2027-01 追加)
- 声: Microsoft のニューラル音声 ja-JP-NanamiNeural(edge-tts、キー不要)。失敗したときだけ標準音声(Haruka)。
- ノイズ対策: ffmpeg で、低域と高域を切り、ノイズを減らし、音量をそろえ、長い無音を詰める(post\voice.py の FILTER)。
- 1日2本: 朝 daily <ch>、夜 daily <ch> --slot pm。予約は meigen 7:00 と 20:00、hakken 7:30 と 20:30(post-tool-daily-<ch> と post-tool-daily-<ch>-pm)。
- 予約は「スリープから起こして実行」「逃した分は起動後に実行」。電源が完全に切れていると動かない。
- PC なしで動かすには、クラウド(GitHub Actions など)への移行が要る。SDXL は GPU が要るので、クラウドでは写真中心になる。
## 「キーン」音の修正と BGM(2027-01-01)
- 原因: 24kHz の声に 12kHz のローパスをかけたため、12kHz の高い音が出た。ローパスをやめ、先に 44.1kHz にそろえる(oice.py の FILTER)。
- BGM: 	ools\make_bgm.py で自作(既存の曲は使わない。著作権の問題なし)。ssets\bgm\calm.mp3(名言)、wonder.mp3(発見)。
- チャンネル設定 gm で曲を選ぶ。音量は声より約16dB小さい(emotion\src\Main.tsx の BGM_VOLUME)。始めと終わりに短いフェード。
## 週ごとの見直し(2027-01 追加)
- 毎週日曜 21:00(日本時間)に、クラウドで `weekly-review` が動く。各チャンネルの直近28日の数字(再生、視聴維持率、高評価、コメント、登録増)を読む。
- 読むだけ。権限は `youtube.upload` と `yt-analytics.readonly`。消す・書き換える権限は持たない。
- 次の調整を `state/tuning/<ch>.json` に保存する: 台本の書き方のひとこと(最大5個、各80字)、好きな分野、控える分野。
  - 台本づくり(`tuning.hint_block`)と、話題の選び方(`pick_person` の重み 2倍/0.5倍)に効く。
  - AI の答えは、件数・長さ・使える分野を絞ってから使う。URL や @ は捨てる。事実や安全の決まりは、調整より優先。
- 動画が5本未満の週や、権限がない週は、前の調整を続ける。
- 公開リポジトリに残るのは、調整のひとことと分野だけ。数字そのものは残さない。
- 手で動かす: `python -m vpost weekly <ch>`
