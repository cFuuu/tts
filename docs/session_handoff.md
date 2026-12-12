# 工作承接計畫（Session Handoff）

> 建立日期：2026-12-13
> 讀者：接手本專案的 AI 工作階段（Claude Code / Antigravity）
> 使用者會離開電腦，**本計畫內的決定與授權均已取得同意**，請連續執行到完成標準，只在第六章列出的情況停下。
> 背景與版本細節以 `docs/tts_project_plan.md` 為準（特別是第七章上游查證紀錄）；`AGENTS.md` 的規範一律適用。

---

## 一、目標與完成標準

**目標：** 產出可試聽的台灣華語女聲與日文女聲（零樣本克隆，不需要訓練）。

**完成標準：** `output/` 內有下列三個檔案，使用**女聲**參考音產生，且能正常播放：

| 檔案 | 需求 | 引擎 | 參考音 → 目標文字 |
| :--- | :--- | :--- | :--- |
| `output/01_ja_to_ja.wav` | 需求 1 | IndexTTS-2.5 | 日文女聲 → 日文 |
| `output/02_ja_to_zh.wav` | 需求 2 | IndexTTS-2.5 | 日文女聲 → 繁體中文 |
| `output/03_tw_to_tw.wav` | 需求 3 | BreezyVoice | 台灣華語女聲 → 繁體中文 |

另外輸出 48 kHz / 16-bit 版本到 `output/48k/`（原生取樣率檔案保留不動），方便匯入剪輯軟體。

「可以用」的定義：**有實際產出、使用者可以試聽**。音質與口音由使用者回來後判斷，不必反覆調參追求品質。

---

> **2026-12-13 更新：** Stage 2–5 已完成，完成標準已達成。實測結果與遇到的問題見 `docs/tts_project_plan.md` 第七章第 5、6 節。
> 使用者後續要求改為 18–25 歲年輕女聲、日文為動漫風格，並提供多個候選比較：候選參考音見 `ref_audio/SOURCES.md`，
> 候選產出在 `output/candidates/`（以 `scripts/make_candidate_jobs.py` 產生工作清單）。

## 二、目前狀態（交接時）

### 環境

| 項目 | 值 |
| :--- | :--- |
| WSL 發行版 | `Ubuntu-26.04`（預設），使用者 `cfu` |
| 專案路徑 | `~/docker-stacks/tts`（`/home/cfu/docker-stacks/tts`） |
| Git | 分支 `main`，遠端 `origin` = `https://github.com/cFuuu/tts.git`（公開倉庫），`gh` 已登入 |
| 工具 | `uv`（`~/.local/bin/uv`，非 login shell 可能不在 PATH）、`git-lfs` 3.7.1、`ffmpeg`、Docker 29.10.1 |
| GPU | RTX 5070 Ti 16GB（`sm_120`），Windows 驅動 610.52 |
| 系統 Python | 3.14.4；本機腳本 `requires-python >=3.12` |

### 已完成

- 專案骨架、`AGENTS.md`（規範主檔）＋ `CLAUDE.md -> AGENTS.md`、`.gitignore`、`.env.example`、`.env`
- `pyproject.toml` / `uv.lock`（requests、soundfile、numpy、huggingface-hub、python-dotenv）
- 舊 Fish Speech 檔案已移除；計畫書已依上游查證修正
- **本機有未 push 的 commit**（包含本文件），Stage 2 完成時一併 push

### 尚未開始

- `scripts/init_assets.py` **仍是舊 Fish Speech 版，不要直接執行**，必須先改寫（Task 2.2）
- `services/`、`docker-compose.yml`、`scripts/verify_all.py` 都還不存在

---

## 三、使用者已確認的決定

1. **需求 2 要做**（日文聲線講中文）。
2. **最短路徑優先，但要讓之後包 API 的改動最小**：每個引擎的推論邏輯寫成一個函式模組（例如 `services/indextts/synth.py` 的 `synthesize(text, ref_wav, ref_text, out_path, **options)`），現在用 CLI 呼叫，之後的 `server.py` 只需 import 同一個函式包成 `POST /v1/tts`。
3. **參考音兩者都用**：先用上游範例音確認流程可跑；再換成女聲參考音產出正式的三個檔案。
4. **測試句子**採用第五章。
5. 用途：**個人使用，不商用**。產出音檔不進 Git（已被 `.gitignore` 排除）。
6. Stage 順序**照原計畫**：Stage 2 → 3（IndexTTS）→ 4（BreezyVoice）→ 5。
7. 建立 4 個 GitHub Issue 追蹤進度。

### 預先授權（使用者已同意，不必再問）

| 代號 | 授權內容 |
| :--- | :--- |
| A | BreezyVoice 依賴升級：`torch` 2.3.1（cu118）→ 2.7+（cu128）、`onnxruntime-gpu` 1.16.0 → CUDA 12 版；`deepspeed` 裝不起來可移除 |
| B | BreezyVoice 找到根本原因後仍無法執行時：改用 IndexTTS 產出替代版 `output/03_tw_to_tw_fallback_indextts.wav`（會帶中國口音，檔名須標示清楚），BreezyVoice 的 issue 保持開啟並寫明原因 |
| C | 上游範例音不是女聲時：從 Hugging Face **不需登入**的 Common Voice CC0 鏡像下載女聲片段（日文、台灣華語各一）。下載前確認該鏡像的授權為 CC0 且未設 gated |
| D | 建立 4 個公開 GitHub Issue；**每完成一個 Stage 就 push**，commit 內文用 `Closes #N` 關閉對應 issue |
| E | 下載量約 30–40 GB（權重約 8.7 GB ＋ 兩個映像檔） |

---

## 四、執行步驟

> commit 格式：`Type: Task X.Y.Z 摘要`，內文逐檔列出變更。每完成一個 Task 就 commit。

### Stage 2：權重下載與參考音（Issue #1）

- **Task 2.1**：用 `gh issue create` 建立 4 個 issue（Stage 2、3、4、5），內文用勾選清單列出本章各 Task；計畫書第七章「待實測」項目掛到對應 issue。只寫技術任務，不寫帳號或路徑以外的個人資訊。
- **Task 2.2**：改寫 `scripts/init_assets.py`（直接修改，不另建新檔）：
  - `snapshot_download` 下載 `IndexTeam/IndexTTS-2.5` → `checkpoints/indextts-2.5/`，`revision="c39ce5ba981572cb187443877ff559dfb246ce63"`
  - 下載 `MediaTek-Research/BreezyVoice` → `checkpoints/breezyvoice/`，`revision="e33b502e0ac21c16b0ee0d00df66ac3fa737393d"`
  - 檢查 `ref_audio/{ja,tw}_sample.{wav,txt}` 是否存在、可讀、為合法 wav，缺檔只警告不中斷
  - `HF_TOKEN` 從 `.env` 讀取（可為空），**不得印出**
- **Task 2.3**：執行 `uv run scripts/init_assets.py`（在背景執行，約 8.7 GB），完成後核對檔案數（IndexTTS 22 個、BreezyVoice 154 個）。
- **Task 2.4**：準備參考音：
  1. 先取得上游範例音（IndexTTS：`ensure_examples_available()`；BreezyVoice：repo 內 `data/example.wav`）作為流程測試用，放在 `ref_audio/examples/`。
  2. 判斷是否為女聲：AI 無法試聽，以基頻中位數估計（`librosa.pyin`，中位數約 > 165 Hz 視為女聲），並在 issue 註明是估計值。
  3. 正式參考音若範例不是女聲，依授權 C 從 Common Voice CC0 鏡像取得：依 metadata 的 `gender` 篩女性、挑同一說話者、清晰無雜音的片段；用 `ffmpeg` 轉單聲道 wav，必要時接成 5–10 秒；逐字稿取自資料集文字，**必須一字不差**。
  4. 產出 `ref_audio/ja_sample.wav` / `.txt`、`ref_audio/tw_sample.wav` / `.txt`，並在 `ref_audio/SOURCES.md` 記錄來源、授權、說話者 ID 與原始檔名（此檔可進 Git，音檔不進）。
- Stage 2 完成 → commit → **push**，關閉 Issue #1。

### Stage 3：IndexTTS-2.5（Issue #2）

- **Task 3.1**：`services/indextts/Dockerfile`
  - Base：`nvidia/cuda:12.8.0-runtime-ubuntu24.04`
  - 系統套件：`git`、`git-lfs`、`ffmpeg`、`libsndfile1`、`curl`、`ca-certificates`；`uv` 從官方映像檔複製
  - Clone `https://github.com/index-tts/index-tts.git` 並 checkout `d9e41aac89fd00b3d71497fddb287b7f24613712`
  - `uv sync`（Python 3.11，**不加** `--all-extras`）
  - 建置結尾驗證 `torch.cuda.get_arch_list()` 含 `sm_120` 且 `torch.version.cuda` 為 12.8
  - 程式碼與權重分離：權重以 volume 掛載，不 COPY 進映像檔
- **Task 3.2**：`services/indextts/synth.py`：`synthesize()` 函式 ＋ `argparse` CLI；以 `from indextts.infer_v2_5 import IndexTTS2` 及 `use_bf16=True` 載入；模型只載入一次，可連續合成多句。
- **Task 3.3**：根目錄 `docker-compose.yml`：服務 `indextts-api`，profile `ja`、`all`，掛載 `./checkpoints`、`./ref_audio`、`./output`，GPU reservation。服務預設指令先用 `sleep infinity` 或 CLI，保留之後改成 `server.py` 的位置；healthcheck 等 server 版再加。
- **Task 3.4**：用範例音試跑一句，確認流程可通。
- **Task 3.5**：用 `ja_sample` 產出 `01_ja_to_ja.wav`、`02_ja_to_zh.wav`，並轉出 48 kHz 版本。
- Stage 3 完成 → commit → **push**，關閉 Issue #2。

### Stage 4：BreezyVoice（Issue #3）

- **Task 4.1**：`services/breezyvoice/Dockerfile`
  - Base：`nvidia/cuda:12.8.0-cudnn-runtime-ubuntu24.04`，`ENV PYTHONUTF8=1`，**Python 3.10**（`ttsfrd` 只有 cp310 wheel）
  - Clone `https://github.com/mtkresearch/BreezyVoice.git` 並 checkout `d592c9d3e8927a0f53f68616387060dcd32a05ea`（無 submodule）
  - 安裝 `requirements.txt` 時排除 `torch`、`torchaudio`、`onnxruntime-gpu`、`deepspeed`，改裝 cu128 版 torch 2.7+ 與 CUDA 12 版 `onnxruntime-gpu`（授權 A）
  - 建置結尾驗證 `sm_120`，並確認 `onnxruntime.get_available_providers()` 含 `CUDAExecutionProvider`
  - 可參考上游 `Dockerfile`、`compose.yaml`、`api.py`
- **Task 4.2**：`services/breezyvoice/synth.py`，介面與 IndexTTS 版相同；確認 `g2pw` 模型的取得方式與存放位置。
- **Task 4.3**：compose 加入 `breezyvoice-api`，profile `tw`、`all`。
- **Task 4.4**：先用 `data/example.wav` 試跑，再用 `tw_sample` 產出 `03_tw_to_tw.wav` 與 48 kHz 版本。
- 失敗處理：找出根本原因（看完整錯誤、確認是哪個套件或 API 不相容），不疊加 workaround。確定無法解決時執行授權 B。
- Stage 4 完成 → commit → **push**，關閉 Issue #3（若走授權 B 則保持開啟）。

### Stage 5：驗收與 VRAM（Issue #4）

- **Task 5.1**：`scripts/verify_all.py`，`--mode ja | ja2zh | tw | all`，檢查檔案存在、`> 50 KB`、時長 `1.5–30 秒`、`RMS > 0.005`。目前檢查既有檔案；之後 API 版本完成時再加呼叫 API 的模式。
- **Task 5.2**：分別記錄兩個引擎推論時的 `nvidia-smi` 顯存峰值，並測試 `--profile all` 同時常駐是否超過 16 GB。
- **Task 5.3**：把實測結果更新到計畫書第七章，並寫最終報告（見第七章）。
- Stage 5 完成 → commit → **push**，關閉 Issue #4。

---

## 五、測試句子

| 檔案 | 目標文字 |
| :--- | :--- |
| `01_ja_to_ja.wav` | こんにちは、今日はいい天気ですね。え、本当にそれでいいの？絶対に負けない、みんなを守るんだから！ |
| `02_ja_to_zh.wav` | 今天天氣很好，我們和朋友一起去散步。垃圾要記得分類，星期三晚上收回收。 |
| `03_tw_to_tw.wav` | 今天天氣很好，我們和朋友一起去散步。垃圾要記得分類，星期三晚上收回收。他們兩個人長得一樣高。這部電影真好[:ㄏㄠ3]看。 |

- 注音標記 `[:ㄏㄠ3]` 只有 BreezyVoice 支援，`02` 不要加。
- 一個檔案放一整段；若引擎單次輸入過長而失敗，再拆句合成後用 `ffmpeg` 串接。

---

## 六、何時停下來

只有以下情況可以停止並等待使用者，停下前把狀況寫進對應 issue 的留言：

1. 需要未在第三章授權範圍內的決定（例如更換引擎、刪除非本計畫建立的檔案）。
2. 找到根本原因後仍無法解決，且沒有已授權的備案。
3. 需要使用者帳號、密碼、sudo 或互動式登入。
4. 完成標準達成（正常結束）。

其他錯誤（建置失敗、套件衝突、路徑錯誤）一律自行排查後繼續。修壞時回到上一個乾淨 commit 再找原因。

---

## 七、最終報告

完成後在最後一則回覆與 Issue #4 留言中列出：

- 三個 wav 的路徑、時長、取樣率、RMS，以及 48 kHz 版本路徑
- 使用的參考音來源（見 `ref_audio/SOURCES.md`）與女聲判斷依據
- 兩個引擎的 VRAM 實測值
- 是否動用授權 B，以及 BreezyVoice 的狀態
- 偏離計畫的地方與原因
- 需要使用者試聽判斷的項目：發音是否正確、口音、聲線相似度、是否有破音或咔噠聲
- 試聽方式：檔案總管開 `\\wsl$\Ubuntu-26.04\home\cfu\docker-stacks\tts\output`

---

## 八、注意事項

- **不得讀取或印出 `.env` 的值**；需要時只用 `grep -o '^[A-Z_]*='` 確認鍵名。
- 若從 Windows 端用 PowerShell 呼叫 `wsl` 執行指令：`wsl` 會把參數交給 shell 重新解析，單引號失效，`$`、`\r`、`\n`、`<`、`|`、括號都會被展開或吃掉。**任何含特殊字元的指令一律寫成 `.sh` 檔再以 `wsl -- bash 檔案` 執行。**
  - ⚠️ 曾發生的事故：`wsl ... sed -i 's/\r$//' 檔案` 實際變成「刪除每行結尾的字母 r」，把 `sr`、`joiner` 截成 `s`、`joine`。
  - Claude Code 的 Write 工具寫出的檔案本來就是 LF，**不需要**再去除 CRLF；要確認時用 `file 檔名`。
  - `$?` 也會在傳入前被展開，log 裡的結束碼不可信，改以輸出內容判斷。
  - 在 WSL 內的 VS Code / 終端機直接執行則無此問題。
- 長時間工作（下載權重、`docker compose build`）放到背景執行，完成後再檢查結果。
- 建立檔案時不覆蓋既有檔案（`cp --update=none`）；修改既有檔案時只動相關部分。
