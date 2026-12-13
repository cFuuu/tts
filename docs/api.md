# 日文語音 API（IndexTTS-2.5）

給 Meta Muse 等外部 AI 代理呼叫的 HTTP API。目前只在本機（RTX 5070 Ti）執行，透過 Cloudflare 臨時網址對外。

## 語音包

| ID | 語言 | 說明 |
| :--- | :--- | :--- |
| `ja_amitaro_normal`（預設） | ja | 日文動漫風格年輕女聲（あみたろ ITA コーパス「ノーマル」） |

- 設定檔：`services/indextts/voices.json`；參考音 `ref_audio/candidates/<id>.wav` 不進 Git，由 `scripts/download_corpora.sh` ＋ `uv run scripts/prepare_ref_audio.py` 在本機產生。
- **標註（必須顯示）**：学習データ：あみたろの声素材工房（https://amitaro.net/）
- 聲音素材檔不得再散布：API 不回傳參考音路徑或內容。
- 模型授權：bilibili Model Use License（權重附帶 `LICENSE`）；月活 1 億或年營收人民幣 10 億以上才需另外申請，且不得用輸出訓練其他商用 AI 模型。

## 啟動與停止

```bash
docker compose --profile ja --profile tunnel up -d   # API ＋ 臨時網址
bash scripts/tunnel_url.sh                           # 查詢目前的臨時網址（每次 tunnel 重啟都會改變）
docker compose --profile ja --profile tunnel stop    # 停止
```

- `TTS_API_TOKEN` 在 `.env`（產生：`openssl rand -hex 32`）；查看 token 請自行在終端機執行 `grep TTS_API_TOKEN .env`，不要貼進對話或程式碼。
- 只開本機 API、不對外：`docker compose --profile ja up -d`，網址 `http://127.0.0.1:8081`。

## 端點

| 方法 | 路徑 | 驗證 | 說明 |
| :--- | :--- | :--- | :--- |
| GET | `/health` | 不需要 | `{"status":"ok","model_loaded":false,...}`；GPU 出錯重啟中回 503 |
| GET | `/voices` | Bearer | 語音包清單與標註文字 |
| POST | `/tts` | Bearer | 合成語音，回傳音訊 |
| GET | `/openapi.json` | 不需要 | 介面定義（代理可讀取） |

`POST /tts` 請求：

```json
{"text": "こんにちは、今日はいい天気ですね。", "voice": "ja_amitaro_normal", "format": "mp3"}
```

- `text`：1–200 字（`TTS_MAX_CHARS`）；`voice` 可省略；`format`：`mp3`（預設，96 kbps）或 `wav`（24 kHz 16-bit）。
- 情緒（選填，省略時語氣跟隨參考音）：
  - `emotion`：`happy`、`angry`、`sad`、`afraid`、`disgusted`、`melancholic`、`surprised`、`calm` 擇一
  - `emotion_strength`：0–1，預設 0.8
  - `emotion_vector`：多種情緒混合，例如 `{"happy": 0.6, "surprised": 0.4}`；不可與 `emotion` 同時使用
  - 伺服器會套用上游 WebUI 的修正：各情緒加權，且總和上限 0.8，避免失真；實際套用值見回應 header `X-Emotion`
  - 情緒會影響語速：sad、melancholic 明顯較慢
- 輸出已做響度標準化（-20 LUFS、True Peak -1.5 dB）。
- 回應 header：`X-Voice`、`X-Voice-Credit`（URL 編碼的標註文字）、`X-Synthesis-Seconds`、`X-Model-Cold-Start`、`X-Emotion`。
- 錯誤碼：401 token 錯誤、404 語音包不存在、422 文字為空或過長、500 合成失敗、503 GPU 錯誤（服務自動重啟，約 1 分鐘後重試）。

```bash
curl -X POST "$URL/tts" -H "Authorization: Bearer $TTS_API_TOKEN" \
  -H "Content-Type: application/json" -d '{"text":"テストです。"}' -o out.mp3
```

## 效能與限制（本機實測）

| 情況 | 耗時 |
| :--- | :--- |
| 模型已載入，約 3–9 秒的語音 | 5–10 秒 |
| 冷啟動（閒置釋放後的第一個請求） | 40–80 秒 |

- 閒置 `TTS_IDLE_SECONDS`（預設 600 秒）後卸載模型，VRAM 約從 6 GB 降到 0.4 GB；下一個請求自動重新載入。
- 一次只合成一句，其他請求排隊。
- Cloudflare 對單一請求約有 100 秒逾時（HTTP 524）：冷啟動接近上限，代理端逾時請設 120 秒以上；失敗時重試一次通常就是已載入狀態。
- API 執行中不要同時用 `docker compose exec ... synth.py` 跑批次：會在另一個程序再載入一份模型，加上 Windows 端占用可能超過 16 GB。批次前先 `docker compose --profile ja --profile tunnel stop`，再用 `docker compose --profile ja run --rm --no-deps -T indextts-api python /app/service/synth.py --jobs ...`。
- 電腦需開機、Windows 不睡眠、Docker Desktop 登入時自動啟動，Muse 才呼叫得到。
- 臨時網址沒有可用性保證，且每次重啟都會改變；長期使用應改用 Cloudflare 帳號＋自有網域的具名 tunnel。

## 在 Muse 設定

1. 啟動服務並取得臨時網址（`bash scripts/tunnel_url.sh`）。
2. 在 Muse 的憑證管理中新增 secret（例如 `TTS_API_TOKEN`），值為 `.env` 裡的 token；不要把 token 打在對話中。
3. 請 Muse 建立自訂連接器或 skill，說明範例：

   > 日文語音合成 API：`POST {網址}/tts`，header `Authorization: Bearer <secret TTS_API_TOKEN>`、`Content-Type: application/json`，body `{"text": "<日文，最多 200 字>"}`，回傳 mp3。可加 `"emotion"`（happy／angry／sad／afraid／disgusted／melancholic／surprised／calm 擇一）與 `"emotion_strength"`（0–1），依台詞情境選擇。逾時設 120 秒，失敗時重試一次。使用產出的聲音時須標註「学習データ：あみたろの声素材工房（https://amitaro.net/）」。

4. 臨時網址改變時，只要更新 Muse 連接器裡的網址。
