# キャラクター素材作成ガイド（ASSETS_GUIDE）

`public/img/` に透過 PNG または透過 WebP を配置すると、内蔵の SVG 仮アバターから自動で実画像へ切り替わります（`.webp` 優先・`.png` 自動対応）。

## 1. 推奨スペック

- **形式:** 透過 WebP（推奨・軽量）または 透過 PNG
- **サイズ:** `720 × 960 px` 前後のバストアップ（全差分を**完全に同じ解像度**に統一）
- **配置基準:** 足元（下端）を画像下端に合わせ、左右中央に配置（CSS `object-position: bottom center` で表示）
- **ファイルサイズ目安:** 1枚あたり 200KB 以下（Fire HD 8 での快適動作のため）

---

## 2. ファイル命名規則

基本パターン: `{speaker}_{emotion}[_{variant}].(webp|png)`

- `speaker`: `caster` / `commentator` / `weather`
- `emotion`: `neutral` / `happy` / `serious`

| バリアント | ファイル名例（`caster` / `neutral`） | 必須度 | 動作 |
| :--- | :--- | :--- | :--- |
| 基本（目開・口閉） | `caster_neutral.webp` / `.png` | **必須（最小構成）** | 1枚だけでも呼吸＋音量バウンスで動作 |
| 口開き | `caster_neutral_talk.webp` / `.png` | 推奨 | 配置すると Web Audio 連動口パクが自動有効化 |
| 目閉じ | `caster_neutral_blink.webp` / `.png` | 推奨 | 配置するとランダムまばたきが自動有効化 |
| 目閉じ＋口開き | `caster_neutral_blink_talk.webp` / `.png` | 任意 | 未配置時は自動で `_blink` / `_talk` へフォールバック |
| 待機専用（任意） | `idle.webp` / `.png` | 任意 | `caster` の待機中のみ使用（未配置時は `caster_neutral`） |

※ 未作成の感情（例: `weather_serious`）は自動的に同キャラの `neutral` にフォールバックします。

---

## 3. AI画像生成で位置ズレさせないコツ

「口閉じ」と「口開き」を別々に新規生成すると、髪や輪郭が動いて口パク時にガタつきます。

1. **ベース画像を1枚だけ確定する**
   - まず `{speaker}_{emotion}.png`（正面〜やや斜めのバストアップ・単色/透過背景）を生成し、必要なら背景透過処理を行う。
2. **インペイント（部分編集）で差分を作る**
   - 確定したベース画像を読み込ませ、**口周辺だけをマスクして「少し口を開けた状態」** を生成 → `_talk` として保存。
   - 同様に **両目だけをマスクして「自然に目を閉じた状態」** を生成 → `_blink` として保存。
3. **WebP へ軽量化（任意）**
   ```powershell
   # ffmpeg 等がある場合の一括変換例
   Get-ChildItem public/img/*.png | ForEach-Object {
     ffmpeg -y -i $_.FullName -lossless 0 -q:v 85 ($_.FullName -replace '\.png$', '.webp')
   }
   ```

---

## 4. ローカルでの見た目・動き確認方法

```powershell
python -m http.server 8000 --directory public
```

ブラウザで `http://localhost:8000/?demo=1` を開き、右上のテストパネルから **全5シーンのデモ再生** や **口パク・まばたき・感情切替** を即時確認できます。
