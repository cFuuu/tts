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
| **作業系統** | Windows 11 | 需開啟 BIOS 虛擬化（Intel VT-x / AMD-V），安裝 Ubuntu 24.04 WSL 2 |
| **顯示卡 (GPU)** | NVIDIA RTX 5070 Ti (16GB VRAM) | Blackwell 架構（`sm_120`）；容器內需 **CUDA 12.8+ & PyTorch `cu128`（2.7+）** |
| **NVIDIA 驅動** | Windows 端 `610.52`（已確認達標） | **只裝在 Windows 端**，切勿在 WSL 2 內安裝 Linux 驅動或 CUDA Toolkit |
| **記憶體 (RAM)** | 32 GB | 透過 `.wslconfig` 限制 WSL 2 上限為 `22GB`，啟用自動記憶體回收 |
| **儲存空間** | C 槽 SSD ＋ D 槽 HDD | **冷熱分離**：專案、容器與模型權重放 WSL `~/`（C 槽 SSD）；原始動畫素材放 D 槽 |
| **開發工具鏈** | VS Code (WSL Remote) + Claude Code + Antigravity | 專案目錄設於 WSL 內 `~/docker-stacks/tts/`；本機腳本以 `uv` 管理 |

---

## 二、系統架構與引擎分工

### 1. 三大需求與引擎對應

| 需求 | 任務內容 | 負責引擎 | 權重來源 (Hugging Face) | 預估 VRAM |
| :--- | :--- | :--- | :--- | :--- |
| **需求 1** | 日文配音 → 日文輸出 | **`IndexTTS-2.5`** | `IndexTeam/IndexTTS-2.5` | ~6–10 GB（BF16） |
| **需求 2** | 日文配音 → 轉成中文 | **`IndexTTS-2.5`** | `IndexTeam/IndexTTS-2.5` | ~6–10 GB（BF16） |
| **需求 3** | 台灣配音 → 台灣口音繁中 | **`MediaTek BreezyVoice`** | `MediaTek-Research/BreezyVoice` | ~4–6 GB |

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
├── CLAUDE.md                        # AI 協作規範單一真實來源
├── AGENTS.md -> CLAUDE.md           # 符號連結（供 Antigravity 等工具自動載入）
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
4. **安裝 WSL 2 (Ubuntu 24.04)**：以系統管理員開啟 PowerShell 執行：
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
   重開機後依指示設定 Ubuntu 帳號密碼。
5. **安裝與設定 Docker Desktop for Windows**：
   - `Settings → General`：勾選 **Use the WSL 2 based engine**
   - `Settings → Resources → WSL integration`：勾選啟用並開啟 **Ubuntu-24.04**，點擊 **Apply & restart**
6. **Stage 0 驗收**：在 Ubuntu 24.04 終端機執行 GPU 穿透測試，確認印出 `RTX 5070 Ti`：
   ```bash
   docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu24.04 nvidia-smi
   ```

---

### Stage 1：WSL 專案初始化與 AI 協作規範對齊
1. 在 Ubuntu 24.04 安裝必要系統工具與 `uv`：
   ```bash
   sudo apt update && sudo apt install -y git git-lfs curl ffmpeg
   git lfs install
   curl -LsSf https://astral.sh/uv/install.sh | sh
   source "$HOME/.local/bin/env"
   ```
2. 建立 `~/docker-stacks/tts/` 目錄結構並執行 `git init`。
3. 建立專案規範檔 `CLAUDE.md`，並建立 `AGENTS.md` 符號連結指向 `CLAUDE.md`（讓 Claude Code 與 Antigravity 共用同一份規則）：
   ```bash
   ln -sf CLAUDE.md AGENTS.md
   ```
4. 建立 `.gitignore`、`.env.example`（定義 `INDEXTTS_PORT=8081`、`BREEZYVOICE_PORT=8082`、`TZ=Asia/Taipei`、`HF_TOKEN=`）與 `.env`。
5. 使用 `uv init --no-readme` 與 `uv add requests soundfile numpy huggingface-hub python-dotenv` 建立本機腳本環境。
6. **Stage 1 驗收**：目錄結構齊備、`uv` 與 `git lfs` 可正常執行、`CLAUDE.md` / `AGENTS.md` 連結有效。

---

### Stage 2：模型權重下載與雙語參考音準備
1. 撰寫 `scripts/init_assets.py`：
   - 下載 `IndexTeam/IndexTTS-2.5` 至 `checkpoints/indextts-2.5/`。
   - 下載 `MediaTek-Research/BreezyVoice` 至 `checkpoints/breezyvoice/`（並確認 `g2pW` 台灣多音字模型就緒）。
   - 驗證 `ref_audio/` 內的參考乾聲是否存在、可讀且為合法 `.wav`（不硬塞不符語言的測試檔）。
2. 準備兩組 5～10 秒乾淨參考音（單人聲、無背景音樂、附正確逐字稿）：
   - `ref_audio/ja_sample.wav` ＋ `ref_audio/ja_sample.txt`（日文角色乾聲與日文台詞）
   - `ref_audio/tw_sample.wav` ＋ `ref_audio/tw_sample.txt`（台灣口音乾聲與繁體中文台詞）
3. **Stage 2 驗收**：兩份模型權重下載無缺檔，兩組參考音檔與對應逐字稿準備完成。

---

### Stage 3：引擎 1 — `IndexTTS-2.5` 容器建置與驗收（需求 1 & 2）
1. 撰寫 `services/indextts/Dockerfile`：
   - Base Image：`nvidia/cuda:12.8.0-runtime-ubuntu24.04`
   - 安裝 `git`、`git-lfs`、`ffmpeg`、`libsndfile1`、`curl` 與 `uv`，指定 **Python 3.11**。
   - Clone `https://github.com/index-tts/index-tts.git`（**鎖定穩定 commit / tag**，避免上游浮動改壞建置）。
   - 安裝依賴後，**強制驗證／重裝 PyTorch `cu128`**（`https://download.pytorch.org/whl/cu128`），確保支援 RTX 5070 Ti (`sm_120`) 不被覆蓋。
2. 撰寫 `services/indextts/server.py`（FastAPI）：
   - 以 `use_bf16=True` 載入 `IndexTTS2`，降低顯存占用並發揮 Blackwell BF16 效能。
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
   - Base Image：**`nvidia/cuda:12.8.0-cudnn-runtime-ubuntu24.04`**（內建 cuDNN 9，確保 `onnxruntime-gpu` 順利啟用 GPU 推論）。
   - 設定 `ENV PYTHONUTF8=1`，指定 **Python 3.10**。
   - Clone `https://github.com/mtkresearch/BreezyVoice.git`（含 `--recursive` submodules，**鎖定穩定 commit**）。
   - 清理 `onnxruntime` 衝突並安裝 CUDA 12 相容之 `onnxruntime-gpu`，最後鎖定 **PyTorch `cu128`** 支援 `sm_120`。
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

---

## 六、Phase 2 預留擴充路線（MVP 驗收後視需求推進）

1. **需求 2 進階去大陸腔（音色與口音分離）**：若 Stage 3 試聽 `02_ja_to_zh.wav` 覺得中國模型口音過重，可新增第三個容器 **`Seed-VC`**，串接為 `BreezyVoice（生成 100% 台灣腔中文底音） → Seed-VC（轉換為日文角色聲線）`，現有兩容器完全沿用。
2. **動畫素材前處理管線**：從 D 槽原始影片自動提取音軌 → UVR5 去伴奏 → 自動裁切 5–10 秒參考乾聲。
3. **低延遲即時串流（Discord / VB-Cable）**：若未來有即時聊天變聲需求，可再補掛低延遲引擎（如 `CosyVoice 3`）與 Windows 端 VB-Cable 串流播放腳本。
