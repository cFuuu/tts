# 參考音來源

> 由 `scripts/prepare_ref_audio.py` 產生。音檔不進 Git，只有本檔與逐字稿的來源紀錄會進版控。
> 女聲判斷依據：資料集自填性別為 female，且基頻中位數 ≥ 165 Hz（自動估計，非人工試聽）。
> 挑選依據：長度 5–10 秒，語速密度（字／秒）優先，雜訊程度（動態範圍）次之；可合併同一說話者的兩段。
> Common Voice 為 CC0；依其使用條款，不得嘗試辨識錄音者身分。本專案僅供個人非商業使用。

## 正式參考音

### `ja_sample.wav`

- 資料集：`fsicoli/common_voice_17_0`（revision `8262c16bf297`，CC0-1.0）
- 長度：6.17 秒，24000 Hz 單聲道；語速密度 9.41 字／秒
- 逐字稿：手を引っ張り、足を引っ張り、体にロープを結びつけて、結んだロープを引っ張り、白いゲルの中から彼を外に連れ出そうとした
- 原始片段：
  - `common_voice_ja_39045028.mp3`（F0 190.7 Hz，動態範圍 31.1 dB）

### `tw_sample.wav`

- 資料集：`OpenFormosa/common_voice_25_zh-TW`（revision `64c9032216e7`，CC0-1.0）
- 長度：5.55 秒，24000 Hz 單聲道；語速密度 4.57 字／秒
- 逐字稿：你可以跟孩子聊些什麼？有錢人都在用的人生時薪思考
- 原始片段：
  - `common_voice_zh-TW_37691125.mp3`（F0 214.7 Hz，動態範圍 26.1 dB）
  - `common_voice_zh-TW_37690818.mp3`（F0 218.4 Hz，動態範圍 30.0 dB）

## 上游範例音（只用於流程測試）

- `examples/indextts_voice_12_ja.wav`：IndexTTS 範例（日文），2.39 秒，F0 94.0 Hz，非女聲或無法判斷（F0 估計）。來源：https://huggingface.co/spaces/IndexTeam/IndexTTS-2-Demo/resolve/main/examples/voice_12.wav
- `examples/indextts_voice_09_zh.wav`：IndexTTS 範例（中文），8.49 秒，F0 236.8 Hz，女聲（F0 估計）。來源：https://huggingface.co/spaces/IndexTeam/IndexTTS-2-Demo/resolve/main/examples/voice_09.wav
- `examples/breezyvoice_example.wav`：BreezyVoice 範例（台灣華語），15.66 秒，F0 212.2 Hz，女聲（F0 估計）。來源：https://raw.githubusercontent.com/mtkresearch/BreezyVoice/d592c9d3e8927a0f53f68616387060dcd32a05ea/data/example.wav
