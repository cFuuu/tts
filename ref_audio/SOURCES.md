# 參考音來源

> 由 `scripts/prepare_ref_audio.py` 產生。音檔不進 Git，只有本檔與逐字稿進版控。
> 女聲判斷：資料集自填性別／語料說明為女性，且基頻中位數 ≥ 165 Hz（自動估計，非人工試聽）。
> 年輕程度：Common Voice 只取自填年齡 teens／twenties；評分時基頻略為加分。
> 挑選依據：長度 5–10 秒，語速密度（字／秒）優先，雜訊程度（動態範圍）次之；可合併同一說話者的兩段。
> 響度：有聲段平均正規化到 -27.0 dBFS（峰值上限 0.9），避免 IndexTTS 輸出因參考音過響而削波。
> 本專案僅供個人非商業使用，不散布參考音與生成音檔。

## 預設參考音

- `ja_sample.wav` ← `candidates/ja_amitaro_runrun.wav`
- `tw_sample.wav` ← `candidates/tw_cv_young_1.wav`

## 候選參考音

### `candidates/ja_amitaro_runrun.wav`

- 風格：動漫風格
- 來源：あみたろの声素材工房 ITA コーパス「るんるん」（弾んだおしゃべり向け、明るい女の子ボイス），https://amitaro.net/voice/corpus-list/ita/
- 授權／條款：あみたろの声素材工房 利用規約：音声合成モデルや AI の学習も可、クレジット表記必須、声素材ファイル自体の再配布は禁止
- 標註文字：学習データ：あみたろの声素材工房（https://amitaro.net/）
- 長度 6.74 秒、24000 Hz 單聲道；平均基頻 453.4 Hz；有聲段平均 -27.0 dBFS
- 逐字稿：（無；IndexTTS 不需要）
- 原始片段：
  - `EMOTION100_001.wav`（F0 552.0 Hz，動態範圍 60.4 dB）
  - `EMOTION100_056.wav`（F0 354.8 Hz，動態範圍 60.2 dB）

### `candidates/ja_amitaro_normal.wav`

- 風格：動漫風格
- 來源：あみたろの声素材工房 ITA コーパス「ノーマル」（読み上げ向け、明るい女の子ボイス），https://amitaro.net/voice/corpus-list/ita/
- 授權／條款：あみたろの声素材工房 利用規約：音声合成モデルや AI の学習も可、クレジット表記必須、声素材ファイル自体の再配布は禁止
- 標註文字：学習データ：あみたろの声素材工房（https://amitaro.net/）
- 長度 7.89 秒、24000 Hz 單聲道；平均基頻 305.3 Hz；有聲段平均 -27.0 dBFS
- 逐字稿：（無；IndexTTS 不需要）
- 原始片段：
  - `emoNormal011.wav`（F0 305.3 Hz，動態範圍 59.3 dB）

### `candidates/ja_tsukuyomi.wav`

- 風格：動漫風格
- 來源：つくよみちゃんコーパス Vol.1（CV.夢前黎、14 歳前後のアニメキャラクター風ボイス），https://tyc.rei-yumesaki.net/material/corpus/
- 授權／條款：つくよみちゃんコーパス 利用規約：外部に公開しない場合は制限なし；公開時はクレジット表記必須、コーパス自体の再配布は原則禁止
- 標註文字：つくよみちゃんコーパス（CV.夢前黎） https://tyc.rei-yumesaki.net/material/corpus/
- 長度 7.59 秒、24000 Hz 單聲道；平均基頻 380.3 Hz；有聲段平均 -28.3 dBFS
- 逐字稿：（無；IndexTTS 不需要）
- 原始片段：
  - `VOICEACTRESS100_007.wav`（F0 380.3 Hz，動態範圍 155.1 dB）

### `candidates/ja_cv_young_1.wav`

- 風格：一般人朗讀（自填年齡 teens／twenties）
- 來源：Common Voice（`fsicoli/common_voice_17_0`，revision `8262c16bf297`）
- 授權／條款：CC0-1.0；依 Common Voice 條款，不得嘗試辨識錄音者身分
- 長度 5.18 秒、24000 Hz 單聲道；平均基頻 198.0 Hz；有聲段平均 -26.3 dBFS
- 逐字稿：手で働くよりももっとよく頭で働くことが出来るとしたらパンのよういくらいはもちろんのことだと思ったからでした。
- 原始片段：
  - `common_voice_ja_38928376.mp3`（F0 198.0 Hz，動態範圍 25.2 dB）

### `candidates/tw_cv_young_1.wav`

- 風格：一般人朗讀（自填年齡 teens／twenties）
- 來源：Common Voice（`OpenFormosa/common_voice_25_zh-TW`，revision `64c9032216e7`）
- 授權／條款：CC0-1.0；依 Common Voice 條款，不得嘗試辨識錄音者身分
- 長度 6.23 秒、24000 Hz 單聲道；平均基頻 267.4 Hz；有聲段平均 -24.8 dBFS
- 逐字稿：正字，寫滿大腿，婆婆媽媽嘰哩呱啦
- 原始片段：
  - `common_voice_zh-TW_22984454.mp3`（F0 252.4 Hz，動態範圍 66.2 dB）
  - `common_voice_zh-TW_22984456.mp3`（F0 282.4 Hz，動態範圍 74.9 dB）

### `candidates/tw_cv_young_2.wav`

- 風格：一般人朗讀（自填年齡 teens／twenties）
- 來源：Common Voice（`OpenFormosa/common_voice_25_zh-TW`，revision `64c9032216e7`）
- 授權／條款：CC0-1.0；依 Common Voice 條款，不得嘗試辨識錄音者身分
- 長度 5.14 秒、24000 Hz 單聲道；平均基頻 216.6 Hz；有聲段平均 -26.9 dBFS
- 逐字稿：有錢人都在用的人生時薪思考，我們為什麼要讀書？
- 原始片段：
  - `common_voice_zh-TW_37690818.mp3`（F0 219.7 Hz，動態範圍 30.0 dB）
  - `common_voice_zh-TW_37691132.mp3`（F0 213.4 Hz，動態範圍 31.2 dB）

### `candidates/tw_cv_young_3.wav`

- 風格：一般人朗讀（自填年齡 teens／twenties）
- 來源：Common Voice（`OpenFormosa/common_voice_25_zh-TW`，revision `64c9032216e7`）
- 授權／條款：CC0-1.0；依 Common Voice 條款，不得嘗試辨識錄音者身分
- 長度 6.27 秒、24000 Hz 單聲道；平均基頻 218.8 Hz；有聲段平均 -26.4 dBFS
- 逐字稿：走進高雄桃源區，公開展覽結束的那一天之前
- 原始片段：
  - `common_voice_zh-TW_19515175.mp3`（F0 231.4 Hz，動態範圍 55.6 dB）
  - `common_voice_zh-TW_19515179.mp3`（F0 206.2 Hz，動態範圍 53.9 dB）

## 上游範例音（只用於流程測試）

- `examples/indextts_voice_12_ja.wav`：IndexTTS 範例（日文），2.39 秒，F0 94.0 Hz，非女聲或無法判斷（F0 估計）。來源：https://huggingface.co/spaces/IndexTeam/IndexTTS-2-Demo/resolve/main/examples/voice_12.wav
- `examples/indextts_voice_09_zh.wav`：IndexTTS 範例（中文），8.49 秒，F0 234.1 Hz，女聲（F0 估計）。來源：https://huggingface.co/spaces/IndexTeam/IndexTTS-2-Demo/resolve/main/examples/voice_09.wav
- `examples/breezyvoice_example.wav`：BreezyVoice 範例（台灣華語），15.66 秒，F0 211.0 Hz，女聲（F0 估計）。來源：https://raw.githubusercontent.com/mtkresearch/BreezyVoice/d592c9d3e8927a0f53f68616387060dcd32a05ea/data/example.wav
