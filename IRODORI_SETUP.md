# Irodori-TTS クラウドGPU セットアップ手順

`my-ai-news` では、ローカルPCを使わずに日本語特化TTSモデル **Irodori-TTS (`Aratako/Irodori-TTS-v5-Small`)** でニュース原稿・時報を読み上げるため、以下のハイブリッド構成を採用しています。

- **Google Colab（無料 T4 GPU）**: 手持ちのリファレンス音声 WAV の試聴・読み上げ品質確認用（`notebooks/irodori_colab.ipynb`）
- **Modal（Serverless GPU）**: 毎日の定時自動配信（GitHub Actions からの HTTP バッチ呼び出し）用（`irodori_modal_app.py`）
- **自動フォールバック**: Modal 側がエラーやタイムアウトになった場合は、既存の **Gemini TTS** へ自動フォールバックして配信を継続します（`IRODORI_FALLBACK_GEMINI=true`）。

> [!IMPORTANT]
> 本リポジトリは Public です。リファレンス音声（`voices/*.wav`）は `.gitignore` により Git へコミットされない設定になっています。音声ファイルは公開リポジトリに置かず、非公開の Modal Volume（`my-ai-news-voices`）へアップロードしてください。

---

## 手順 1: Google Colab で声質・読み上げをテストする（任意・推奨）

1. [notebooks/irodori_colab.ipynb](notebooks/irodori_colab.ipynb) を Google Colab で開きます。
2. メニュー **ランタイム → ランタイムのタイプを変更 → T4 GPU** を選択します。
3. セルを順に実行し、権利クリア済みのリファレンス音声 WAV（5〜15秒程度）を3人分アップロードします：
   - `caster.wav`（女性メインキャスター）
   - `commentator.wav`（男性コメンテーター）
   - `weather.wav`（お天気キャスター）
4. サンプルニュースの読み上げ品質を確認します。必要に応じて最後のセルから時報15時間分（`01.wav`〜`23.wav`）を生成・ダウンロードし、`public/audio/time/` へ配置することもできます。

---

## 手順 2: Modal の初期設定とリファレンス音声のアップロード

Modal の Starter プランには毎月 **$30 の無料クレジット** が含まれています（L4/T4 で 1日2回×1〜2分の生成なら月額 $1〜$2 未満で収まります）。

1. Modal CLI をインストールしてログインします：
   ```bash
   pip install modal
   modal setup
   ```
2. 非公開 Volume を作成し、3キャラのリファレンス音声をアップロードします：
   ```bash
   modal volume create my-ai-news-voices
   modal volume put my-ai-news-voices ./voices/caster.wav /caster.wav
   modal volume put my-ai-news-voices ./voices/commentator.wav /commentator.wav
   modal volume put my-ai-news-voices ./voices/weather.wav /weather.wav
   ```

---

## 手順 3: 認証トークン（Modal Secret）の作成

公開エンドポイントの不正利用を防ぐため、ランダムな Bearer トークンを設定します。

```bash
# 例: 任意の長いランダム文字列を生成して登録
modal secret create irodori-tts-auth IRODORI_API_TOKEN="<ここに任意の長い秘密トークン>"
```

---

## 手順 4: Modal アプリのデプロイと疎通確認

```bash
modal deploy irodori_modal_app.py
```

- デフォルト GPU は `L4` です。`T4` に変更したい場合はデプロイ時に `IRODORI_MODAL_GPU=T4 modal deploy irodori_modal_app.py` を指定してください。
- デプロイ完了時に表示される Web エンドポイント URL（例: `https://<workspace>--my-ai-news-irodori-tts-irodorittsservice-web.modal.run`）を控えます。
- ヘルスチェックでモデルと音声ファイルの認識を確認します（Windows PowerShell では `curl` が `Invoke-WebRequest` のエイリアスのため、`curl.exe` または `Invoke-RestMethod` を使用してください）：
  ```powershell
  curl.exe -i -L https://<あなたのModal URL>/health
  # または
  Invoke-RestMethod https://<あなたのModal URL>/health
  ```
  `{"status":"ok","model":"Aratako/Irodori-TTS-v5-Small","gpu":"L4","voices":["caster","commentator","weather"]}` のように返れば準備完了です。

---

## 手順 5: GitHub Actions の設定と動作確認

GitHub リポジトリの **Settings → Secrets and variables → Actions** で以下を設定します。

1. **Secrets（Repository secrets）**
   - `IRODORI_API_TOKEN`: 手順 3 で設定した秘密トークン
2. **Variables（Repository variables）**
   - `IRODORI_API_URL`: 手順 4 の Modal エンドポイント URL（末尾 `/synthesize-batch` あり・なしどちらでも可）
   - `TTS_PROVIDER`: `irodori`（既存 Gemini TTS に戻したい場合は `gemini` に変更）
   - `IRODORI_FALLBACK_GEMINI`: `true`（障害時に Gemini TTS へフォールバック）

### 手動テスト
1. GitHub の **Actions → Daily AI News Deploy → Run workflow** で `tts_provider: irodori`、`scheduled: false` を選んで実行し、1〜2分程度で WAV 生成と GitHub Pages デプロイが完了することを確認します。
2. 時報音声も統一する場合は、**Actions → Generate Time Signal Audio → Run workflow** で `tts_provider: irodori`、`force: true` を選んで実行します。

---

## 課金・運用の注意点

- Modal ダッシュボードの Billing 設定で、意図しない超過を防ぐために **Spend Limit（利用上限）** を設定しておくことを推奨します。
- `scaledown_window=60` のため、1番組の全セリフを 1 回の `/synthesize-batch` リクエストで合成した後、約60秒で GPU コンテナは自動停止し待機課金は発生しません。
