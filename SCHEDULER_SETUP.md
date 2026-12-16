# 外部スケジューラ（cron-job.org）設定手順

GitHub Actions の `schedule`（cron）は混雑時に数時間〜十数時間の遅延やスキップが発生するため、無料の外部スケジューラ **cron-job.org** から GitHub REST API（`workflow_dispatch`）を放送15分前に呼び出し、定刻配信を行います。

> [!IMPORTANT]
> 本手順のジョブは `ref: "main"` でワークフローを起動します。作業ブランチの変更を **`main` ブランチへマージ・push した後** にテスト・有効化してください。

---

## 手順 1: GitHub Fine-grained Personal Access Token (PAT) を発行

1. GitHub 右上のアイコン → **Settings** → 左メニュー最下部の **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token** を開く。
2. 以下を設定して発行し、生成されたトークン（`github_pat_...`）を控える：
   - **Token name**: `my-ai-news-cron`（任意）
   - **Expiration**: 任意の有効期限（例: 90 days / 1 year。※ 期限切れ前に再発行・更新が必要です）
   - **Repository access**: **Only select repositories** → `nekohiroshi3392/my-ai-news`
   - **Permissions → Repository permissions**:
     - **Actions**: **Read and write**（これ以外は不要）

---

## 手順 2: cron-job.org で 4 つのジョブを登録

[cron-job.org](https://cron-job.org/) にログインし、**Create cronjob** から以下 4 件を作成します。

### 共通設定（4 ジョブすべて同じ）

- **URL**:
  ```text
  https://api.github.com/repos/nekohiroshi3392/my-ai-news/actions/workflows/daily-news.yaml/dispatches
  ```
- **Execution schedule → Timezone**: `Asia/Tokyo`
- **ADVANCED → Request method**: `POST`
- **ADVANCED → Headers**（5 件追加）:
  | Key | Value |
  |---|---|
  | `Accept` | `application/vnd.github+json` |
  | `Authorization` | `Bearer <手順1で発行したPAT>` |
  | `X-GitHub-Api-Version` | `2022-11-28` |
  | `Content-Type` | `application/json` |
  | `User-Agent` | `my-ai-news-cron` |

---

### ジョブ 1: 深夜 0:00 JST 放送用（毎日 23:45 JST 起動）

- **Title**: `my-ai-news midnight (23:45 JST)`
- **Schedule**: 毎日 `23:45`（Custom: 分 `45` / 時 `23` / 日 `*` / 月 `*` / 曜日 `*`）
- **Request body**:
  ```json
  {"ref":"main","inputs":{"slot":"midnight","scheduled":"true"}}
  ```

### ジョブ 2: 平日朝 8:00 JST 放送用（月〜金 07:45 JST 起動）

- **Title**: `my-ai-news morning (07:45 JST)`
- **Schedule**: 月〜金 `07:45`（Custom: 分 `45` / 時 `7` / 日 `*` / 月 `*` / 曜日 `1-5`）
- **Request body**:
  ```json
  {"ref":"main","inputs":{"slot":"morning","scheduled":"true"}}
  ```
  > ※ 日本の祝日は `generate.py` が `jpholiday` で自動判定してスキップします。

### ジョブ 3: 土日祝昼 12:00 JST 放送用（毎日 11:45 JST 起動）

- **Title**: `my-ai-news noon (11:45 JST)`
- **Schedule**: 毎日 `11:45`（Custom: 分 `45` / 時 `11` / 日 `*` / 月 `*` / 曜日 `*`）
- **Request body**:
  ```json
  {"ref":"main","inputs":{"slot":"noon","scheduled":"true"}}
  ```
  > ※ 平日と重なる祝日に対応するため毎日指定とし、非祝日の平日は `generate.py` が自動スキップします。

### ジョブ 4: 毎日夜 21:00 JST 放送用（毎日 20:45 JST 起動）

- **Title**: `my-ai-news night (20:45 JST)`
- **Schedule**: 毎日 `20:45`（Custom: 分 `45` / 時 `20` / 日 `*` / 月 `*` / 曜日 `*`）
- **Request body**:
  ```json
  {"ref":"main","inputs":{"slot":"night","scheduled":"true"}}
  ```

---

## 手順 3: 動作確認

1. `cron-job.org` の各ジョブ設定画面で **TEST RUN** を押し、HTTP ステータス **204 No Content** が返ることを確認する。
2. GitHub リポジトリの **Actions** タブで `Daily AI News Deploy` が起動し、`Check broadcast schedule` ステップのログに `[SCHEDULE] should_run=... scheduled_at=...` が出力されることを確認する。
3. **即時再生テストしたい場合**:
   - GitHub Actions UI の **Run workflow** から `scheduled: false`（デフォルト）で実行するか、テスト時の Request body で `"scheduled":"false"` を指定する。

---

## 注意事項

- **PAT の有効期限更新**: 設定した期限が切れると API が `401 Unauthorized` になり起動しなくなります。期限前に新しいトークンを発行し、4 ジョブの `Authorization` ヘッダーを更新してください。
- **リポジトリ非公開化やワークフロー名変更時**: ワークフローファイル名を変更した場合は URL 末尾の `daily-news.yaml` も合わせて更新してください。
