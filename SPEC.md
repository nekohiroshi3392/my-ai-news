# my-ai-news 仕様書

## 1. プロジェクト概要
毎朝自動で最新ニュースと天気予報を取得し、AIによる「台本生成（討論含む）」と「音声合成」を行って、Webブラウザ（PC / Fire HD 8のFully Kiosk Browser等）で自動再生するAIニュース番組システム。

- **リポジトリ:** `nekohiroshi3392/my-ai-news` (Public)
- **公開URL:** `https://nekohiroshi3392.github.io/my-ai-news/`

---

## 2. システム構成・技術スタック

### インフラ・自動実行
- **CI/CD & ホスティング:** GitHub Actions + GitHub Pages
- **ワークフロー構成:** `.github/workflows/daily-news.yaml`
  - `build` ジョブ（生成・アーティファクトアップロード）と `deploy` ジョブ（Pages公開）の2ジョブ構成
- **実行スケジュール:** 毎日 6:40 JST（`cron: '40 21 * * *'`）および手動実行（`workflow_dispatch`）

### バックエンド（番組生成スクリプト）
- **言語:** Python 3.12 (`generate.py`)
- **依存ライブラリ (`requirements.txt`):** `feedparser`, `google-genai`
- **ニュース取得:** NHKニュース RSS（`https://www.nhk.or.jp/rss/news/cat0.xml`）から最新3件
- **天気取得:** Open-Meteo API（高松市: 緯度 `34.3401`, 経度 `134.0434` / APIキー不要）
- **台本生成:** Gemini API (`gemini-2.5-flash` / JSON形式出力)
- **音声生成:** Gemini 3.8 Flash-Lite TTS (`gemini-3.8-flash-lite-tts`)
  - **API方式:** Interactions API (`client.interactions.create()`)
  - **APIバージョン:** `v1beta` (`http_options={"api_version": "v1beta"}`)
  - **出力形式:** Base64デコードしたWAVファイル（`public/data/00.wav`, `01.wav`...）

### フロントエンド（再生プレイヤー）
- **構成:** 静的HTML / CSS / JavaScript (`public/index.html`)
- **自動再生ロジック:**
  - 起動時および1分ごとに `data/script.json` をポーリング取得
  - `localStorage` の `lastNewsId` と `data.id` を比較し、未再生なら番組を再生
  - ブラウザの自動再生ブロック（`NotAllowedError`）時は再生済みにせず、手動再生ボタン（`▶ ニュースを再生`）を案内

---

## 3. ディレクトリ構成

```text
my-ai-news/
├── .github/
│   └── workflows/
│       └── daily-news.yaml   # 定時実行・ビルド・Pagesデプロイ設定
├── public/                   # GitHub Pages 公開対象
│   ├── index.html            # 番組再生プレイヤー
│   ├── img/                  # キャラクター立ち絵（透過PNG）
│   │   ├── idle.png
│   │   ├── caster_neutral.png / caster_happy.png / caster_serious.png
│   │   ├── commentator_neutral.png / commentator_happy.png / commentator_serious.png
│   │   └── weather_neutral.png / weather_happy.png
│   └── data/                 # 自動生成される番組データ（.gitignore対象）
│       ├── script.json
│       └── 00.wav, 01.wav, ...
├── generate.py               # ニュース・天気取得、台本・音声生成スクリプト
├── requirements.txt          # Python依存パッケージ
├── .gitignore                # .env, __pycache__/, public/data/ を除外
└── SPEC.md                   # 本仕様書