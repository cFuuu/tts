# 本地自架雙引擎 AI 配音系統（TTS Server）— 實作計畫

> **專案名稱：** `tts`  
> **架構路線：** 路線 1 — 雙引擎分流（`IndexTTS-2.5` ＋ `MediaTek BreezyVoice`）  
> **核心目標：**  
> 1. **需求 1（日配 → 日文）**：輸入日文角色參考乾聲，生成高表現力日文配音（`.wav`）  
> 2. **需求 2（日配 → 中文）**：輸入日文角色參考乾聲，跨語言生成繁體中文（先以中國開源模型直測聽感，預留 Phase 2 台灣腔升級路線）  
> 3. **需求 3（台灣配音）**：輸入台灣人參考乾聲，生成道地台灣口音繁體中文（零中國腔、支援注音破音字控制）  
> **部署定位：** Windows 11（WSL 2 + Docker Desktop）開發測試，未來無痛遷移至獨立 Linux 伺服器  

---

## 一、硬體與系統環境規格

| 項目 | 確認規格 | 技術備註與限制 |
| :--- | :--- | :--- |
| **作業系統** | Windows 11 | 需開啟 BIOS 虛擬化（Intel VT-x / AMD-V），安裝 Ubuntu 26.04 WSL 2 |
| **顯示卡 (GPU)** | NVIDIA RTX 5070 Ti (16GB VRAM) | Blackwell 架構（`sm_120`）；容器內需 **CUDA 12.8+ & PyTorch `cu128`（2.7+）** |
| **NVIDIA 驅動** | Windows 端 `610.52`（已確認達標） | **只裝在 Windows 端**，切勿在 WSL 2 內安裝 Linux 驅動或 CUDA Toolkit |
| **記憶體 (RAM)** | 32 GB | 透過 `.wslconfig` 限制 WSL 2 上限為 `22GB`，啟用自動記憶體回收 |
| **儲存空間** | C 槽 SSD ＋ D 槽 HDD | **冷熱分離**：專案、容器與模型權重放 WSL `~/`（C 槽 SSD）；原始動畫素材放 D 槽 |
| **開發工具鏈** | VS Code (WSL Remote) + Claude Code + Antigravity | 專案目錄設於 WSL 內 `~/docker-stacks/tts/`；本機腳本以 `uv` 管理 |

---

## 二、系統架構與引擎分工

### 1. 三大需求與引擎對應

| 需求 | 任務內容 | 負責引擎 | 權重來源 (Hugging Face) | 權重大小 | 預估 VRAM（未實測） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **需求 1** | 日文配音 → 日文輸出 | **`IndexTTS-2.5`** | `IndexTeam/IndexTTS-2.5` | 5.49 GB | ~6–10 GB（BF16） |
| **需求 2** | 日文配音 → 轉成中文 | **`IndexTTS-2.5`** | `IndexTeam/IndexTTS-2.5` | （同上） | ~6–10 GB（BF16） |
| **需求 3** | 台灣配音 → 台灣口音繁中 | **`MediaTek BreezyVoice`** | `MediaTek-Research/BreezyVoice` | 3.21 GB | ~4–6 GB |

> VRAM 數字為原計畫估計，官方未公布，需於 Stage 5 以 `nvidia-smi` 實測。上游版本與依賴的查證結果見第七章。

### 2. 服務拓撲與統一 API 介面

```text
WSL 本機控制 / 驗收腳本 (uv run scripts/verify_all.py)
   │  統一 HTTP 介面: GET /v1/health、POST /v1/tts
   │
   ├──► [容器 1] indextts-api    (127.0.0.1:8081) ──► IndexTTS-2.5 (Python 3.11 + CUDA 12.8)
   │       • mode=ja_dub   : 需求 1（日配 → 日文）
   │       • mode=ja_to_zh : 需求 2（日配 → 中文）
   │
   └──► [容器 2] breezyvoice-api (127.0.0.1:8082) ──► BreezyVoice (Python 3.10 + CUDA 12.8 cuDNN)
           • mode=tw_dub   : 需求 3（台灣配音 → 道地台灣口音繁中，支援注音控制）
```

### 3. 16GB VRAM 管理策略
- **隔離部署**：兩套引擎拆為兩個獨立 Docker 容器，各自鎖定對應 Python 版本與依賴，完全避免相依衝突。
- **Compose Profiles 彈性啟停**：
  - `docker compose --profile ja up -d`：僅啟動 `indextts-api`（安全不爆顯存，專跑需求 1 & 2）
  - `docker compose --profile tw up -d`：僅啟動 `breezyvoice-api`（安全不爆顯存，專跑需求 3）
  - `docker compose --profile all up -d`：同時啟動兩個服務，方便短句快速盲測（於 Stage 5 實測 16GB 同時常駐峰值顯存）

### 4. 統一 HTTP API 契約（兩容器共用規格）
- **`GET /v1/health`**
  - 回傳 `200 OK` 及 JSON：`{"status": "ok", "engine": "...", "device": "cuda"}`
- **`POST /v1/tts`**（JSON Request → 回傳 `audio/wav` bytes）
  ```json
  {
    "text": "要合成的目標文字（BreezyVoice 支援注音標記如 [:ㄏㄠ3]）",
    "ref_audio_b64": "<base64 encoded wav>",
    "ref_text": "參考乾聲對應的正確逐字稿",
    "options": {}
  }
  ```

---

## 三、目標專案目錄結構（WSL 內）

所有專案檔案建置於 WSL 檔案系統內 `~/docker-stacks/tts/`，嚴格使用相對路徑與全小寫命名：

```text
~/docker-stacks/tts/
├── AGENTS.md                        # AI 協作規範單一真實來源（各家 AI 工具共用）
├── CLAUDE.md -> AGENTS.md           # 符號連結（供 Claude Code 自動載入）
├── .gitignore                       # 排除模型權重、音檔、.env、.venv
├── .env.example                     # 環境變數範本
├── .env                             # 本機實際設定（不進 Git）
├── docker-compose.yml               # 雙服務編排（含 profiles 與 healthcheck）
├── pyproject.toml                   # 本機控制與驗收腳本依賴（uv 管理）
├── services/
│   ├── indextts/
│   │   ├── Dockerfile               # CUDA 12.8 + Python 3.11 + PyTorch cu128 + IndexTTS-2.5
│   │   └── server.py                # 輕量 FastAPI 封裝
│   └── breezyvoice/
│       ├── Dockerfile               # CUDA 12.8 cuDNN + Python 3.10 + PyTorch cu128 + BreezyVoice
│       └── server.py                # 輕量 FastAPI 封裝
├── checkpoints/                     # Volume 掛載（模型權重，不進映像檔與 Git）
│   ├── indextts-2.5/
│   └── breezyvoice/
├── ref_audio/                       # Volume 掛載（參考乾聲與逐字稿）
│   ├── ja_sample.wav
│   ├── ja_sample.txt
│   ├── tw_sample.wav
│   └── tw_sample.txt
├── output/                          # Volume 掛載（生成語音輸出）
│   └── .gitkeep
└── scripts/
    ├── init_assets.py               # 自動下載兩套模型權重並檢查參考音素材
    └── verify_all.py                # 一鍵測試與自動驗收 3 大需求
```

---

## 四、分階段實作與驗收計畫

### Stage 0：Windows 端手動基礎環境建置
> 本階段由使用者於 Windows 端手動完成（不需要在 WSL 內裝任何驅動或 CUDA Toolkit）。

1. **確認 BIOS 虛擬化已啟用**：開啟「工作管理員 → 效能 → CPU」確認「虛擬化：已啟用」。
2. **確認 NVIDIA 驅動**：PowerShell 執行 `nvidia-smi`，已確認為 `610.52`（符合 ≥ 572.xx）。
3. **建立 `.wslconfig`**：於 `C:\Users\<你的Windows帳號>\.wslconfig` 建立純文字檔（注意不可為 `.wslconfig.txt`）：
   ```ini
   [wsl2]
   memory=22GB
   swap=8GB
   autoMemoryReclaim=gradual
   ```
   存檔後於 PowerShell 執行 `wsl --shutdown` 使其生效。
4. **安裝 WSL 2 (Ubuntu 26.04)**：以系統管理員開啟 PowerShell 執行：
   ```powershell
   wsl --install -d Ubuntu-26.04
   wsl --set-default Ubuntu-26.04
   ```
   重開機後依指示設定 Ubuntu 帳號密碼。
5. **安裝與設定 Docker Desktop for Windows**：
   - `Settings → General`：勾選 **Use the WSL 2 based engine**
   - `Settings → Resources → WSL integration`：勾選啟用並開啟 **Ubuntu-26.04**，點擊 **Apply & restart**
6. **Stage 0 驗收**：在 Ubuntu 26.04 終端機執行 GPU 穿透測試，確認印出 `RTX 5070 Ti`（測試映像檔的 `ubuntu24.04` 是容器內系統，與 WSL 版本無關）：
   ```bash
   docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu24.04 nvidia-smi
   ```

---

### Stage 1：WSL 專案初始化與 AI 協作規範對齊
1. 在 Ubuntu 26.04 安裝必要系統工具與 `uv`：
   ```bash
   sudo apt update && sudo apt install -y git git-lfs curl ffmpeg
   git lfs install
   curl -LsSf https://astral.sh/uv/install.sh | sh
   source "$HOME/.local/bin/env"
   ```
2. 建立 `~/docker-stacks/tts/` 目錄結構並執行 `git init`。
3. 建立專案規範檔 `AGENTS.md`（單一真實來源），並建立 `CLAUDE.md` 符號連結指向 `AGENTS.md`（讓 Claude Code 與 Antigravity 等工具共用同一份規則）：
   ```bash
   ln -sf AGENTS.md CLAUDE.md
   ```
4. 建立 `.gitignore`、`.env.example`（定義 `INDEXTTS_PORT=8081`、`BREEZYVOICE_PORT=8082`、`TZ=Asia/Taipei`、`HF_TOKEN=`）與 `.env`。
5. 使用 `uv init --bare` 與 `uv add requests soundfile numpy huggingface-hub python-dotenv` 建立本機腳本環境，並將 `pyproject.toml` 的 `requires-python` 設為 `>=3.12`（`uv init` 會依系統 Python 3.14 寫成 `>=3.14`，遷移到較舊 Ubuntu 時會無法安裝）。
6. **Stage 1 驗收**：目錄結構齊備、`uv` 與 `git lfs` 可正常執行、`AGENTS.md` / `CLAUDE.md` 連結有效。

---

### Stage 2：模型權重下載與雙語參考音準備
1. 撰寫 `scripts/init_assets.py`：
   - 下載 `IndexTeam/IndexTTS-2.5` 至 `checkpoints/indextts-2.5/`（約 5.49 GB，鎖定 HF revision `c39ce5ba9815`）。
   - 下載 `MediaTek-Research/BreezyVoice` 至 `checkpoints/breezyvoice/`（約 3.21 GB，鎖定 HF revision `e33b502e0ac2`；`BreezyVoice-300M` 指向同一份內容，擇一即可），並確認 `g2pW` 台灣多音字模型就緒（`g2pw` 套件的模型取得方式待 Stage 4 確認）。
   - 驗證 `ref_audio/` 內的參考乾聲是否存在、可讀且為合法 `.wav`（不硬塞不符語言的測試檔）。
2. 準備兩組 5～10 秒乾淨參考音（單人聲、無背景音樂、附正確逐字稿）：
   - `ref_audio/ja_sample.wav` ＋ `ref_audio/ja_sample.txt`（日文角色乾聲與日文台詞）
   - `ref_audio/tw_sample.wav` ＋ `ref_audio/tw_sample.txt`（台灣口音乾聲與繁體中文台詞）
3. **Stage 2 驗收**：兩份模型權重下載無缺檔，兩組參考音檔與對應逐字稿準備完成。

---

### Stage 3：引擎 1 — `IndexTTS-2.5` 容器建置與驗收（需求 1 & 2）
1. 撰寫 `services/indextts/Dockerfile`：
   - Base Image：`nvidia/cuda:12.8.0-runtime-ubuntu24.04`（已確認存在）
   - 安裝 `git`、`git-lfs`、`ffmpeg`、`libsndfile1`、`curl` 與 `uv`，指定 **Python 3.11**（上游要求 `>=3.10,<3.12`）。
   - Clone `https://github.com/index-tts/index-tts.git` 並 checkout **`d9e41aac89fd00b3d71497fddb287b7f24613712`**（`main`，比 `v2.5.0` 多 11 個修正，含 WAV 飽和破音與 `do_sample` 參數修正，見第七章）。
   - 以上游的 `uv sync` 安裝依賴（**不加** `--all-extras`：DeepSpeed 需 `nvcc`，`runtime` 映像檔沒有）。上游 `pyproject.toml` 已指定 `torch==2.8.*` 並從 `cu128` 索引安裝，不需另外重裝；建置結尾仍須驗證 `sm_120`。
2. 撰寫 `services/indextts/server.py`（FastAPI）：
   - 以 `from indextts.infer_v2_5 import IndexTTS2` 及 `IndexTTS2(cfg_path=".../config.yaml", model_dir="...", use_bf16=True)` 載入，降低顯存占用並發揮 Blackwell BF16 效能。
   - 若要用文字控制情緒（`use_emo_text=True`），建構時需加 `use_qwen_emo=True`，否則上游會丟出 `RuntimeError`。
   - 實作 `GET /v1/health` 與 `POST /v1/tts`（支援情緒參考音或情緒控制選填參數）。
3. 啟動與檢視日誌：
   ```bash
   docker compose --profile ja up -d --build
   docker compose logs -f indextts-api
   ```
4. **Stage 3 驗收**：
   - 產出 `output/01_ja_to_ja.wav`（**需求 1**：日文參考音 → 日文台詞）
   - 產出 `output/02_ja_to_zh.wav`（**需求 2**：日文參考音 → 繁體中文台詞）
   - 通過自動音訊檢查，並由人工試聽評估日配演技與日轉中聽感。

---

### Stage 4：引擎 2 — `BreezyVoice` 容器建置與驗收（需求 3）
1. 撰寫 `services/breezyvoice/Dockerfile`：
   - Base Image：**`nvidia/cuda:12.8.0-cudnn-runtime-ubuntu24.04`**（已確認存在，內建 cuDNN 9，確保 `onnxruntime-gpu` 順利啟用 GPU 推論）。
   - 設定 `ENV PYTHONUTF8=1`，指定 **Python 3.10**（**硬性限制**：`requirements.txt` 內的 `ttsfrd` wheel 只有 `cp310` 版）。
   - Clone `https://github.com/mtkresearch/BreezyVoice.git` 並 checkout **`d592c9d3e8927a0f53f68616387060dcd32a05ea`**（上游沒有任何 tag；也沒有 submodule，`third_party/` 已直接收在 repo 內，不需 `--recursive`）。
   - 上游 `requirements.txt` 鎖定 `torch==2.3.1`（`cu118`）與 `onnxruntime-gpu==1.16.0`（CUDA 11 版），**兩者都不支援 `sm_120`**，必須改裝 **PyTorch `cu128`（2.7+）** 與 CUDA 12 版 `onnxruntime-gpu`。CosyVoice 程式碼在新版 torch 下的相容性需實測（見第七章風險）。
   - 上游已附 `Dockerfile`、`compose.yaml` 與 `api.py`（OpenAI 相容 API），撰寫時可參考。
2. 撰寫 `services/breezyvoice/server.py`（FastAPI）：
   - 實作與引擎 1 一致的 `GET /v1/health` 與 `POST /v1/tts`，並完整保留 BreezyVoice 的注音標記語法（例如強制指定破音字讀音）。
3. 啟動與檢視日誌：
   ```bash
   docker compose --profile tw up -d --build
   docker compose logs -f breezyvoice-api
   ```
4. **Stage 4 驗收**：
   - 產出 `output/03_tw_to_tw.wav`（**需求 3**：台灣參考音 → 台灣口音繁體中文，測試句涵蓋典型台灣破音字如「和、垃圾、星期、一樣」）。
   - 通過自動音訊檢查，人工試聽確認為自然台灣口音、無中國捲舌腔。

---

### Stage 5：統一驗收腳本、VRAM 壓測與遷移 SOP
1. 撰寫 `scripts/verify_all.py`：
   - 支援 `--mode ja | ja2zh | tw | all`。
   - 自動執行音訊驗收指標：
     - 檔案存在且大小 `> 50 KB`
     - 音訊時長合理（`1.5s <= duration <= 30.0s`）
     - 音量振幅正常（`RMS > 0.005`，非全靜音或破音壞檔）
2. 實測 `docker compose --profile all up -d` 同時啟動兩服務時的 `nvidia-smi` 顯存占用峰值，記錄日常最佳操作模式（常駐雙開 vs 按 profile 切換）。
3. 確認未來遷移獨立 Linux 主機 SOP：
   - 新主機安裝 NVIDIA 驅動 ＋ NVIDIA Container Toolkit → `git clone` 專案 → 複製 `checkpoints/` 與 `ref_audio/` → `cp .env.example .env && docker compose --profile all up -d --build`。

---

## 五、RTX 5070 Ti（Blackwell）專屬避坑檢查表

- [ ] **PyTorch `cu128` 防覆蓋**：兩份 Dockerfile 建置結尾皆驗證 `python -c "import torch; print(torch.__version__, torch.cuda.get_arch_list())"` 包含 `sm_120`。
- [ ] **cuDNN 相依完整**：`BreezyVoice` 必用含 `cudnn` 的 CUDA 12.8 runtime 映像檔，避免 `onnxruntime-gpu` 靜默降級回 CPU。
- [ ] **UTF-8 環境變數**：`BreezyVoice` 容器必須設置 `PYTHONUTF8=1`，避免繁中／注音處理編碼錯誤。
- [ ] **鎖定上游版本**：兩個 Git repo 與主要套件版本皆鎖定，避免日後重編映像檔時因上游 API 改版而中斷。
- [ ] **BreezyVoice 舊版依賴覆蓋**：確認 `torch` 與 `onnxruntime-gpu` 都已換成 CUDA 12 版本，沒有被 `requirements.txt` 的 `cu118` / 1.16.0 拉回去。
- [ ] **IndexTTS 不裝 DeepSpeed**：`runtime` 映像檔沒有 `nvcc`，`uv sync` 不加 `--all-extras`。

---

## 六、Phase 2 預留擴充路線（MVP 驗收後視需求推進）

1. **需求 2 進階去大陸腔（音色與口音分離）**：若 Stage 3 試聽 `02_ja_to_zh.wav` 覺得中國模型口音過重，可新增第三個容器 **`Seed-VC`**，串接為 `BreezyVoice（生成 100% 台灣腔中文底音） → Seed-VC（轉換為日文角色聲線）`，現有兩容器完全沿用。
2. **動畫素材前處理管線**：從 D 槽原始影片自動提取音軌 → UVR5 去伴奏 → 自動裁切 5–10 秒參考乾聲。
3. **低延遲即時串流（Discord / VB-Cable）**：若未來有即時聊天變聲需求，可再補掛低延遲引擎（如 `CosyVoice 3`）與 Windows 端 VB-Cable 串流播放腳本。

---

## 七、上游版本查證紀錄（2026-12-13）

> 以 `git ls-remote`、GitHub API、Hugging Face API 與 `docker manifest inspect` 實際查詢。重新建置前若要升級版本，先更新本章再改 Dockerfile。

### 1. 鎖定版本

| 項目 | 鎖定值 | 備註 |
| :--- | :--- | :--- |
| `index-tts` 程式碼 | `d9e41aac89fd00b3d71497fddb287b7f24613712`（`main`，2026-09-29） | Tag 只有 `v1.5.0`、`v2.0.0`、`v2.5.0`（2026-08-13）；`main` 比 `v2.5.0` 多 11 個 commit |
| `IndexTeam/IndexTTS-2.5` 權重 | HF revision `c39ce5ba981572cb187443877ff559dfb246ce63` | 22 個檔案、5.49 GB，未設 gated；授權欄為 `other`（bilibili Model License） |
| `BreezyVoice` 程式碼 | `d592c9d3e8927a0f53f68616387060dcd32a05ea`（`main`，2025-06-21） | 沒有 tag、沒有 submodule，最後更新為 2025-06 |
| `MediaTek-Research/BreezyVoice` 權重 | HF revision `e33b502e0ac21c16b0ee0d00df66ac3fa737393d` | 154 個檔案、3.21 GB，Apache-2.0；`BreezyVoice-300M` 回傳相同 revision |
| IndexTTS 基底映像檔 | `nvidia/cuda:12.8.0-runtime-ubuntu24.04` | 已確認存在 |
| BreezyVoice 基底映像檔 | `nvidia/cuda:12.8.0-cudnn-runtime-ubuntu24.04` | 已確認存在（`12.8.1-cudnn-runtime-ubuntu24.04` 亦存在） |

### 2. 選 `main` commit 而非 `v2.5.0` tag 的原因

`v2.5.0` 之後的修正中，與推論品質直接相關的有：

- `ee40fa7d6c6b`：寫檔前正規化波形，避免 WAV 飽和破音（#773）
- `6e353fe2611a`：`do_sample` 參數在 v2 / v2.5 沒有正確傳遞（#768）
- `d9e41aac89fd`：句尾加淡出，避免停止符過早時的咔噠聲（#806）
- `9ebf46dd3ea9`、`e3f3c60d4555`：v2.5 推論效能改善（#816、#796）

其餘為 WebUI 與文件修正，不影響 API 服務。

### 3. 上游依賴需求

| 項目 | IndexTTS（`v2.5.0` 的 `pyproject.toml`） | BreezyVoice（`requirements.txt`） |
| :--- | :--- | :--- |
| Python | `>=3.10,<3.12` | 3.10（`ttsfrd` 只有 `cp310` wheel） |
| PyTorch | `torch==2.8.*`，已設定 `cu128` 索引 | `torch==2.3.1`，`cu118` 索引 → **需覆蓋** |
| ONNX Runtime | — | `onnxruntime-gpu==1.16.0`（CUDA 11）→ **需覆蓋** |
| DeepSpeed | 選用 extra（`0.17.1`） | `0.14.2`（Linux 必裝）→ 需評估是否移除 |
| 安裝方式 | `uv sync` | `pip install -r requirements.txt` |

### 4. 尚未查證／待實測

| # | 項目 | 何時處理 |
| :--- | :--- | :--- |
| 1 | 兩個引擎的實際 VRAM 占用，以及雙開是否超過 16 GB | ✅ 已實測，見第 5 節 |
| 2 | BreezyVoice（CosyVoice 架構）在 torch 2.7+ / cu128 下能否執行 | ✅ 可執行，見第 5 節 |
| 3 | BreezyVoice 的 `deepspeed==0.14.2` 在 runtime 映像檔能否安裝，或可否移除 | ✅ 已移除 |
| 4 | `g2pw` 套件的模型下載方式與存放位置 | ✅ 見第 5 節 |
| 5 | bilibili Model License 對個人用途與聲音克隆的限制（使用者已閱讀） | — |

> 已確認：`v2.5.0` 到鎖定的 `main` commit 之間只改了推論程式、WebUI、測試與文件，`pyproject.toml` 未變動，第 3 節的依賴需求同樣適用。

### 5. 實測結果（2026-12-13）

| 項目 | 結果 |
| :--- | :--- |
| IndexTTS-2.5 VRAM（BF16，單句推論） | allocated 5.50 GB、reserved 5.87 GB；模型載入約 45 秒 |
| BreezyVoice VRAM（單句推論） | allocated 2.25 GB、reserved 4.53 GB；模型載入約 76 秒 |
| 兩引擎同時推論 | 整張卡峰值 10.94 GiB（含 Windows 閒置約 1.9 GiB），**未超過 16 GB，可雙開** |
| BreezyVoice 在 torch 2.7.1 / cu128 | **可執行**（第 4 節第 2 項已解決） |
| BreezyVoice 的 `deepspeed` | 已移除，推論不需要（第 4 節第 3 項已解決） |
| `g2pw` 模型 | 首次使用時自動下載到 `checkpoints/g2pw/G2PWModel`；`bert-base-chinese` tokenizer 存在 `checkpoints/hf_home` |
| BreezyVoice 台灣讀音 | g2pW 自動將「垃圾」標為 `[:ㄌㄜ4]` `[:ㄙㄜ4]`（台灣口語讀音） |
| 速度 | IndexTTS 約 1–2 倍即時；BreezyVoice 約 2.5–5 倍即時（12–21 秒語音需 30–100 秒） |
| 映像檔大小 | `local/indextts` 34.3 GB、`local/breezyvoice` 23.4 GB |

### 6. 實作時遇到的問題與根本原因

| 問題 | 根本原因 | 處理方式 |
| :--- | :--- | :--- |
| IndexTTS 啟動時 `PermissionError: .../tagger_cache` | 上游把 WeTextProcessing 規則快取寫在套件目錄，容器以 UID 1000 執行無寫入權限 | 建置時以 `prewarm.py` 預先產生快取 |
| IndexTTS 輸出約 2% 取樣點削波 | 上游生成時以 `torch.clamp` 硬削；參考音過響（-21 dBFS）時輸出超出範圍 | 參考音改以有聲段平均 -27 dBFS 正規化；驗收加入削波檢查 |
| `openai-whisper==20231117` 建置失敗 | 其 `setup.py` 需要 `pkg_resources`，setuptools 81 起已移除 | 以 `--build-constraints` 限制 `setuptools<81` |
| BreezyVoice `'Loader' object has no attribute 'max_depth'` | HyperPyYAML 1.2.2 未設 `ruamel.yaml` 上限，裝到不相容的 0.19 | 鎖定 `ruamel.yaml<0.19` |
| BreezyVoice `No module named 'pkg_resources'`（執行期） | Matcha-TTS 需要 `pkg_resources`，venv 內為 setuptools 84 | venv 內鎖定 `setuptools<81` |
| 兩引擎同時啟動時 `CUDA-capable device(s) is/are busy` | 推測為 WSL 下兩程序同時初始化 CUDA 的競爭（運算模式為 Default；錯開 20 秒即正常） | 同時使用時錯開啟動；日後 API 版模型常駐即不會同時初始化 |
| 建置 log 的結束碼永遠是 0 | 從 PowerShell 呼叫 `wsl ... bash -c '...$?...'` 時，`$?` 在傳入前就被展開 | 以 log 內的 `ERROR` / `failed to solve` 與映像檔是否存在判斷 |
