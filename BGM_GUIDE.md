# 番組BGM配置ガイド（BGM_GUIDE）

`public/audio/bgm/` に 4 曲の音声ファイルを配置すると、番組の進行に合わせて自動でBGMが切り替わります（未配置のトラックがあっても番組の再生自体は止まらずスキップされます）。

---

## 1. 基本の4曲とファイル名

デフォルトの `public/audio/bgm/manifest.json` では、以下の 4 ファイルを参照しています。

| トラックキー | ファイルパス | 流れる場面 | 開始位置 | ループ | 基準音量 |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `opening` | `public/audio/bgm/opening.mp3` | 番組開始時のオープニング演出（約10秒） | `0秒` | なし | `0.82` |
| `news` | `public/audio/bgm/news.mp3` | 総合ニュース・解説・経済・スポーツ | `30秒` | あり（30秒〜） | `0.36` |
| `weather` | `public/audio/bgm/weather.mp3` | お天気コーナー（`weather_map`） | `0秒` | あり | `0.42` |
| `ending` | `public/audio/bgm/ending.mp3` | SNSトレンド締め（`sns_trend`）＋終了後余韻 | `0秒` | あり | `0.45` → 余韻 `0.68` |

---

## 2. 推奨スペックと音量正規化

- **形式:** MP3（`128kbps` / `44.1kHz` / ステレオ推奨。`.m4a` / `.ogg` / `.wav` を使う場合は `manifest.json` の `src` を書き換えてください）
- **長さの目安:**
  - `opening.mp3`: 5〜15秒程度（先頭4秒で本編 `news` へクロスフェードします。4秒未満のジングルなら曲終了と同時に本編へ進みます）
  - `news.mp3` / `weather.mp3` / `ending.mp3`: 30秒〜2分程度のループ向け音源（4曲合計 1〜3MB 程度に抑えると Fire HD 8 でも高速に読み込めます）

### `ffmpeg` を使ったMP3変換・音量揃えの例

複数サイト・複数ツールで作った音源の音量差をなくすには、`-16 LUFS` 前後にラウドネス正規化してMP3化するのがおすすめです。

```powershell
# 単一ファイルを -16 LUFS・MP3 128kbps に変換
ffmpeg -y -i input_opening.wav -af loudnorm=I=-16:TP=-1.5:LRA=11 -ar 44100 -b:a 128k public/audio/bgm/opening.mp3
```

---

## 3. `public/audio/bgm/manifest.json` のカスタマイズ

- **`openingDurationMs`**: オープニング演出の待ち時間（ミリ秒、デフォルト `10000`）。
- **`crossfadeMs`**: コーナー切替時のクロスフェード時間（ミリ秒、デフォルト `2000`）。
- **`startSec`**: トラックの再生開始位置（秒、デフォルト `0`。`news` はイントロを飛ばして `30` 秒から再生＆ループ時も30秒へ復帰）。
- **`outroHoldMs` / `outroFadeOutMs`**: SNSトレンド終了後の余韻保持時間（`700`）とフェードアウト時間（`1800`）。
- **将来 `economy` / `sports` に専用BGMを割り当てたい場合**:
  `tracks` に `"economy"` や `"sports"` を追加すると、そのコーナーだけ自動で別曲が流れます（未指定時は `news` を使用）。

```json
"economy": {
  "src": "audio/bgm/economy.mp3",
  "volume": 0.12,
  "loop": true,
  "label": "経済・テック"
}
```

---

## 4. Public リポジトリでの著作権・ライセンス注意

本リポジトリは Public 公開されているため、**「音声ファイル自体の再配布禁止」となっているフリーBGM音源をそのままコミットしない**ようご注意ください。
実音源を含める場合は、以下のいずれかをご利用ください：
- CC0（パブリックドメイン）または再配布許可ライセンス（CC BY 4.0 等・必要に応じクレジット表記）の音源
- ご自身で制作したオリジナル音源
- 公開利用・再配布が許可されたプランで生成した AI 音楽（Suno / Udio 等）
