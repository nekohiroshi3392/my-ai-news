# my-ai-news 仕様書

## 1. プロジェクト概要
毎朝自動で最新ニュース・天気予報・SNSトレンドを取得し、AIによる「台本生成（討論＋SNSトレンド締め含む）」と「音声合成」を行って、Webブラウザ（PC / Fire HD 8のFully Kiosk Browser等）で自動再生するAIニュース番組システム。

- **リポジトリ:** `nekohiroshi3392/my-ai-news` (Public)
- **公開URL:** `https://nekohiroshi3392.github.io/my-ai-news/`

---

## 2. システム構成・技術スタック

### インフラ・自動実行
- **CI/CD & ホスティング:** GitHub Actions + GitHub Pages
- **ワークフロー構成:** `.github/workflows/daily-news.yaml`
  - `build` ジョブ（生成・アーティファクトアップロード）と `deploy` ジョブ（Pages公開）の2ジョブ構成
  - `workflow_dispatch` で実行モード（`realtime` / `batch`）、放送枠（`slot`）、定刻予約モード（`scheduled`: `'false'` / `'true'`）を選択可能
  - GitHub Actions 標準 `schedule`（cron）の遅延・欠落を回避するため、外部スケジューラ（`cron-job.org`）から `workflow_dispatch`（`scheduled: "true"`）で放送15分前に定刻起動する（設定手順は `SCHEDULER_SETUP.md`）
- **実行スケジュール:**
  - **平日:** 08:00 JST（07:45 JST生成）・21:00 JST（20:45 JST生成）・00:00 JST（23:45 JST生成）
  - **土日祝（`jpholiday` で日本の祝日・振替休日判定）:** 12:00 JST（11:45 JST生成）・21:00 JST（20:45 JST生成）・00:00 JST（23:45 JST生成）
  - 手動実行（`workflow_dispatch` で `scheduled: "false"`）では `scheduled_at` なしで即時再生

### バックエンド（番組生成スクリプト）
- **言語:** Python 3.12 (`generate.py`)
- **依存ライブラリ (`requirements.txt`):** `feedparser`, `google-genai`, `jpholiday`
- **ニュース取得:**
  - 総合ニュース: NHKニュース RSS（`https://www.nhk.or.jp/rss/news/cat0.xml`）から未放送3件（不足時はNHKカテゴリ別RSS `cat1`〜`cat6` から補完）
  - 経済・テックニュース: テック専門4RSS（ITmedia AI+ / CNET Japan / PC Watch / GIZMODO JP）から均等に候補取得（見出し＋リード本文、総合・既放送との重複・PR除外）
  - スポーツニュース: NHKスポーツ RSS（`https://www.nhk.or.jp/rss/news/cat7.xml`）から候補8件（見出し＋リード本文、総合・既放送との重複除外）
- **放送間の重複防止（1日＋直近24時間）:**
  - 公開中の `data/history.json`（未作成時は `data/script.json` へフォールバック）およびローカル履歴から直近24時間（`HISTORY_WINDOW_HOURS=24`）＋同一 `target_date` の放送実績を取得し、URL正規化・見出し正規化/類似度判定・トレンドキーワード正規化で既放送トピックを自動除外（全枯渇時は必要最低件数のみ履歴分から安全補填）。
  - AI選定時は `candidate_index` で元記事とURLを紐付けるとともに、既放送トピック一覧をプロンプトへ渡して別メディアによる同一話題の重複選定も抑止し、生成後に直近48時間分を `public/data/history.json` へ保存。
- **天気取得:** Open-Meteo API（高松市: 緯度 `34.3401`, 経度 `134.0434` / APIキー不要）
- **去年同日の出来事取得（夜21時枠向け）:** Wikipedia API（`Portal:最近の出来事` / 年別ページ）＋ GoogleニュースRSS補完（APIキー不要）
- **SNSトレンド取得:** Google Trends 日本版 RSS（`https://trends.google.co.jp/trending/rss?geo=JP` / APIキー不要）
- **台本生成:** Gemini API（`SCRIPT_MODEL` 環境変数で指定可能、デフォルト `gemini-flash-latest` / `response_schema` による構造化JSON出力）
  - **番組構成:** `studio`（時間帯別挨拶） → NHK総合ニュース3件＋討論（`discussion`） → `economy`（AI・ロボット・ガジェット等の経済・テック3本＋討論） → `sports`（スポーツ記事：キャスター単独2件＋コメンテーター注目1件） → `weather_map`（朝8時/土日祝12時は今日の天気＆天気または記念日の短いトリビア、夜21時は明日の天気＆去年の同じ日付の出来事プレイバックコメント、深夜0時は1日の天気振り返り＆ほっこりコメント） → `sns_trend`（キャスター単独でSNSトレンド紹介＆感想で締め）
  - **誤読対策:** 画面字幕用の `text` と音声合成専用の `reading` を分離出力し、さらに `PRONUNCIATION_DICT` / `normalize_reading()` で固有名詞・略語・テック略称（DX/EV/PC/GPU/LLM/IoT/5G等）・スポーツ略称（W杯・NBA・MLB等）・記号を正規化
- **音声生成:**
  - **デフォルト:** Gemini 3.8 Flash-Lite TTS（`TTS_MODEL` 環境変数で指定可能、デフォルト `gemini-3.8-flash-lite-tts`）
  - **Irodori-TTS（オプション・クラウドGPU）:** `TTS_PROVIDER=irodori` 指定時、Modal Serverless GPU（[irodori_modal_app.py](irodori_modal_app.py) / `Aratako/Irodori-TTS-v5-Small`）の `POST /synthesize-batch` を1回呼び出して全セリフを一括合成。API障害・タイムアウト時は `IRODORI_FALLBACK_GEMINI=true` により既存の Gemini TTS へ自動フォールバック（セットアップ手順は [IRODORI_SETUP.md](IRODORI_SETUP.md)）。
  - **試聴・声質テスト用 Colab ノートブック:** `notebooks/irodori_colab.ipynb`（無料 T4 GPU 上で3キャラのリファレンス音声テストや時報一括生成が可能）
  - **RPM制限対策（Gemini TTS時）:** `TTS_MIN_INTERVAL_SEC`（デフォルト `6.5` 秒＝約9.2 RPM以下）の間隔制御と、`429`/一時エラー時の指数バックオフ自動リトライ（最大5回）を実装
  - **出力形式:** WAVファイル（`public/data/00.wav`, `01.wav`... / 24kHz 16-bit mono PCM）
- **実行モード (`--mode` / `EXECUTION_MODE`):**
  - `realtime`（デフォルト・開発用）: 同期API（`models.generate_content` + `interactions.create`）で即時生成
  - `batch`（本番運用向け）: Gemini Batch API（`client.batches.create` / 約50%コスト削減）を使用。失敗・タイムアウト時は `realtime` へ自動フォールバック

### フロントエンド（再生プレイヤー）
- **構成:** 静的HTML / CSS / ES Modules（ビルドツール不要、`public/index.html`, `public/css/style.css`, `public/js/*.js`）
- **キャラクターアニメーション（PNGTuber方式）:**
  - `lip-sync.js`: `Web Audio API (AnalyserNode)` によるリアルタイム音量解析口パク（EMA平滑化＋ヒステリシス＋疑似口パクフォールバック）
  - `character.js`: 透過 WebP/PNG 差分の事前デコード＆瞬時切替、ランダムまばたき、実画像未配置時の内蔵 SVG 仮アバターフォールバック
  - `style.css`: Fire HD 8 向けの軽量 GPU アニメーション（呼吸・揺れ・発話バウンス・うなずき・討論2人スポットライト）
- **自動再生ロジック:**
  - 起動時および1分ごとに `data/script.json` をポーリング取得
  - `localStorage` の `lastNewsId` と `data.id` を比較し、未再生なら番組を再生
  - ブラウザの自動再生ブロック（`NotAllowedError`）時は再生済みにせず、手動再生ボタン（`▶ ニュースを再生`）を案内
- **時報機能（毎時00分アナウンス）:**
  - 事前1回バッチ生成（`generate_time_signals.py` / `.github/workflows/generate-time-signals.yaml`）により、対象14時間分のキャスター音声WAVと `manifest.json` を `public/audio/time/` に静的配置
  - **スケジュール:** 平日 20:00〜01:00（21:00・00:00 除く → `20, 22, 23, 1` 時）、土日祝 09:00〜01:00（12:00・21:00・00:00 除く → `9〜11, 13〜20, 22, 23, 1` 時）
  - **ニュース優先スキップ:** ニュース枠（毎日 21:00・0:00・平日 8:00・土日祝 12:00）、番組再生中、および未再生ニュースの予約時刻（`scheduled_at`）前後5分以内は自動スキップ
  - **演出:** Web Audio API による2音チャイム後に12時間制アナウンス（「午前9時をお知らせします。」等）を再生し、キャスターの口パク連動・時計パネル強調表示を実施
- **画面スリープ（自動消灯・省電力待機）機能（`screen-sleep.js`）:**
  - **デフォルトスケジュール:** 就寝（毎日 `02:00〜07:00`）、平日留守（土日・日本の祝日除く平日 `09:00〜18:00`）。`manifest.json` / `script.json` の `holidays` と連動して土日祝の留守消灯を自動スキップ
  - **表示モード & 省電力:** 設定パネル（`⚙`）で「真っ黒」/「極暗時計（焼き付き防止微小シフト付き）」を切替可能。スリープ中は全画面 `#000000` オーバーレイ表示に加え、CSSアニメーション・まばたき・原稿探しアニメ・毎秒時計更新を停止して省電力化（番組・時報・予約ニュース2分前には自動復帰）
  - **操作:** 画面タップで10分一時点灯、`🌙` ボタンで即時手動消灯、設定パネルで「今日は在宅（当日のみ留守消灯スキップ）」・時間帯変更（`localStorage` 保存）に対応
  - **Fully Kiosk Browser JS 連携:** `window.fully.setScreenBrightness` が利用可能な環境（JavaScript Interface 有効時）では、Web側の消灯と連動してバックライト輝度を `0` に下げ、復帰時に元の輝度へ自動復元（無料版やPCブラウザでもそのままWeb黒画面スリープとして動作）
- **番組BGM機能（`bgm.js` / `public/audio/bgm/manifest.json`）:**
  - **演出フロー:** 番組開始時にオープニング演出（約10秒、`opening` 曲） → ニュース本編（`studio` / `discussion` / `economy` / `sports` は `news` 曲を30秒地点から再生・ループ、設定追加で個別曲も可） → お天気コーナー（`weather` 曲） → SNSトレンド締め（`ending` 曲） → 終了後約2.5秒のアウトロ余韻（少し持ち上げてフェードアウト）後に `idle` 復帰
  - **音声分離 & フェード:** `lip-sync.js` の `AnalyserNode` と完全に別系統のデュアルデッキ再生＋Web Audio `GainNode` クロスフェード（約2秒）を採用し、口パク誤反応を防止。未配置トラックは番組再生を止めずに安全スキップし、`NotAllowedError` 時のみ自動再生ブロック扱いとする
  - **設定UI:** 設定パネル（`⚙`）から BGM ON/OFF・音量スライダー（`localStorage` 保存）・配置チェック・各トラック試聴が可能（詳細は [BGM_GUIDE.md](BGM_GUIDE.md)）

---

## 3. ディレクトリ構成

```text
my-ai-news/
├── .github/
│   └── workflows/
│       ├── daily-news.yaml           # 定時実行・ビルド・Pagesデプロイ設定
│       └── generate-time-signals.yaml # 時報音声の一括事前生成（手動実行）
├── public/                   # GitHub Pages 公開対象
│   ├── index.html            # 番組再生プレイヤー
│   ├── audio/
│   │   ├── bgm/              # 番組BGM（opening/news/weather/ending.mp3）と manifest.json
│   │   └── time/             # 事前生成された時報WAV（01.wav〜23.wav）と manifest.json
│   ├── css/
│   │   └── style.css         # シーン背景・UI・キャラクターモーション・スリープ画面
│   ├── js/
│   │   ├── app.js            # 番組制御・ポーリング・時報・スリープ統合・デモUI
│   │   ├── bgm.js            # 番組BGM再生・デュアルデッキクロスフェード・設定管理
│   │   ├── pacing.js         # ニュース記事間・コーナー間の自然な間（ポーズ）制御
│   │   ├── screen-sleep.js   # 就寝・留守自動消灯スケジュール・省電力制御・Fully輝度連携
│   │   ├── time-signal.js    # 時報スケジュール・祝日判定・ニュース重複スキップ
│   │   ├── economy.js        # 経済・テック記事正規化・切替インデックス
│   │   ├── sports.js         # スポーツ記事正規化・切替インデックス・ティッカー整形
│   │   ├── stage.js          # シーン切替・時計・天気・経済・スポーツ・SNSトレンド・テロップ
│   │   ├── character.js      # 差分解決・まばたき・SVG仮アバター
│   │   └── lip-sync.js       # Web Audio API 音声連動口パク・時報チャイム
│   ├── img/                  # キャラクター立ち絵（透過WebP / 透過PNG）
│   │   └── {speaker}_{emotion}[_talk|_blink|_blink_talk].(webp|png)
│   └── data/                 # 自動生成される番組データ（.gitignore対象）
│       ├── script.json       # id, weather, headlines, economy, sports, holidays, sns_trend, lines
│       ├── history.json      # 直近48時間の放送履歴（1日内の重複ニュース除外用）
│       └── 00.wav, 01.wav, ...
├── tests/                    # 自動テスト（test_bgm.mjs / test_pacing.mjs / test_screen_sleep.mjs / test_time_signal.mjs / test_sports.mjs / test_economy.mjs / test_time_signals.py / test_irodori_tts.py / test_sports_news.py / test_economy_news.py / test_weather_prompt.py / test_news_dedup.py）
├── notebooks/
│   └── irodori_colab.ipynb   # Google Colab (T4 GPU) での Irodori-TTS 試聴・時報生成ノートブック
├── ASSETS_GUIDE.md           # キャラクター素材作成ガイド
├── BGM_GUIDE.md              # 番組BGM配置・音量調整ガイド
├── IRODORI_SETUP.md          # Irodori-TTS クラウドGPU (Modal + Colab) セットアップ手順
├── SCHEDULER_SETUP.md        # 外部スケジューラ（cron-job.org）設定手順
├── generate.py               # ニュース・天気・トレンド取得、台本・音声生成スクリプト
├── generate_time_signals.py  # 時報音声（14時間分）の一括バッチ生成スクリプト
├── irodori_modal_app.py      # Modal Serverless GPU (Irodori-TTS v5-Small) Web API アプリ
├── requirements.txt          # Python依存パッケージ
├── .gitignore                # .env, __pycache__/, public/data/, voices/ を除外
└── SPEC.md                   # 本仕様書
```
