# 本地自架 AI 語音合成工作流（TTS Server）— 部署與開發手冊

> ⚠️ **已過時**：本文件為 Fish Speech V1.5 單引擎方案，已由 [tts_project_plan.md](tts_project_plan.md)（IndexTTS-2.5 + BreezyVoice 雙引擎）取代，僅保留供參考。

> **專案名稱：** `tts`
> **目標引擎：** Fish Speech V1.5（鎖定 git tag `v1.5.1`，Zero-shot 零樣本克隆）
> **核心目標：** 驗證「日文角色參考音 → 生成可用繁體中文語音（`.wav`）」
> **架構定位：** Windows 11（WSL 2 + Docker Desktop）開發測試，未來遷移至獨立 Linux 伺服器
> **模型授權：** Fish Speech V1.5 權重為 **CC-BY-NC-SA-4.0（僅限非商業用途）**；程式碼為 Apache-2.0

---

## 零、目前進度

| Stage | 項目 | 狀態 |
| :--- | :--- | :--- |
| 1 | NVIDIA 驅動（610.52）、`.wslconfig`、WSL 2 + Ubuntu-26.04、Docker Desktop + WSL integration、GPU 穿透 | ✅ 完成 |
| 2 | Ubuntu 內安裝 `uv`、`ffmpeg`、Git 身分設定 | ⏳ 未完成 |
| 2 | 建立 `~/docker-stacks/tts`，以 VS Code WSL Remote 開啟 | ⏳ 未完成 |
| 3 | Dockerfile / docker-compose.yml | ⏳ 未開始 |
| 4 | 權重下載、參考音準備、合成驗收 | ⏳ 未開始 |

---

## 一、硬體與系統環境規格

| 項目 | 規格 | 技術備註與限制 |
| :--- | :--- | :--- |
| **作業系統** | Windows 11 | BIOS 需啟用虛擬化（Intel VT-x / AMD-V），WSL 2 + Ubuntu 26.04 |
| **顯示卡 (GPU)** | NVIDIA RTX 5070 Ti（16GB VRAM） | Blackwell 架構（`sm_120`），Windows 驅動需 **572.xx 以上**；容器內 PyTorch 需 **2.7+ 且為 `cu128` 版本** |
| **記憶體 (RAM)** | 32 GB | 透過 `.wslconfig` 限制 WSL 2 上限 `22GB`，並啟用自動回收 |
| **儲存空間** | SSD（C 槽）+ HDD（D 槽） | **冷熱分離：** 容器、程式碼、模型權重放 C 槽 WSL `~/`；原始動畫素材放 D 槽 |
| **開發工具鏈** | VS Code + Claude Code + Antigravity | 統一透過 WSL Remote 開啟 `~/docker-stacks/tts/`；本機腳本使用 `uv` 管理 |
| **模型權重** | Hugging Face `fishaudio/fish-speech-1.5` | 約 1.47 GB；未見 gated 限制，Token 為選填（加速或避免限流用） |

---

## 二、Stage 1：Windows 11 基礎環境建置

### 1.1 檢查 Windows 端 NVIDIA 驅動

在 PowerShell 執行，確認驅動版本 ≥ 572.xx、CUDA Version ≥ 12.8：

```powershell
nvidia-smi
```

> **黃金法則：** 只在 Windows 端安裝/更新 NVIDIA 驅動，**絕對不要**在 WSL 的 Ubuntu 內安裝 Linux 版 NVIDIA 驅動。

### 1.2 建立 `.wslconfig`（限制記憶體、開啟自動回收）

建立 `C:\Users\<Windows帳號>\.wslconfig`（注意不要存成 `.wslconfig.txt`）：

```ini
[wsl2]
memory=22GB
swap=8GB
autoMemoryReclaim=gradual
```

- 不建立時，WSL 2 預設上限為主機 RAM 的一半（16GB），本專案也能運作；建立的好處是閒置記憶體會還給 Windows，且建置/載入模型時較不易 OOM。
- 若 Windows 端常開大量程式而感到卡頓，可將 `memory` 調回 `16GB`。
- 修改後需執行 `wsl --shutdown` 才會生效（會同時停止 Docker Desktop 引擎與所有容器）。

### 1.3 安裝 WSL 2（Ubuntu 26.04）並設為預設

以系統管理員身分開啟 PowerShell：

```powershell
wsl --install -d Ubuntu-26.04
```

重開機後設定 Linux 使用者名稱與密碼（建議全小寫英文）。接著**務必**把預設發行版設為 Ubuntu（安裝 Docker Desktop 後預設可能是 `docker-desktop`）：

```powershell
wsl --set-default Ubuntu-26.04
wsl -l -v   # 確認 * 標記在 Ubuntu-26.04
```

開啟 Ubuntu 終端機的方式：PowerShell 輸入 `wsl`、Windows Terminal 下拉選單選「Ubuntu 26.04」，或開始功能表搜尋「Ubuntu 26.04」。提示字元為 `使用者@電腦名稱:~$` 即代表在 Ubuntu 內。

### 1.4 安裝 Docker Desktop 並驗證 GPU 穿透

1. 下載並安裝 Docker Desktop for Windows。
2. **Settings → General：** 勾選 *Use the WSL 2 based engine*。
3. **Settings → Resources → WSL integration：** 勾選 *Enable integration with my default WSL distro*，並開啟 **Ubuntu-26.04**，按 *Apply & restart*。
   - *Resources → Advanced* 頁面的資源上限由 `.wslconfig` 管理，無需調整；Disk image 預設位於 C 槽，符合冷熱分離規劃。
4. 在 **Ubuntu 終端機**執行 GPU 穿透測試：

```bash
docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu24.04 nvidia-smi
```

順利印出 RTX 5070 Ti 資訊即代表成功。

---

## 三、Stage 2：WSL 2 專案目錄初始化與 AI 開發規範

> 以下指令全部在 **Ubuntu 終端機**執行，不是 PowerShell。

### 3.1 安裝基礎工具與 Git 身分

```bash
sudo apt update && sudo apt install -y git curl ffmpeg
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env

git config --global user.name "你的名字"
git config --global user.email "你的信箱"
```

> `ffmpeg` 在本機僅供後續「動畫抽音軌」使用，Day 1 驗收不需要；容器內會另外安裝。

### 3.2 建立專案目錄並以 VS Code WSL Remote 開啟

```bash
mkdir -p ~/docker-stacks/tts/{checkpoints,ref_audio,output,scripts}
cd ~/docker-stacks/tts
git init
code .
```

之後在這個 VS Code 視窗（左下角顯示 `WSL: Ubuntu-26.04`）中啟動 Claude Code。

最終目錄結構：

```text
~/docker-stacks/tts/
├── CLAUDE.md                 # AI 協作規範（Claude Code / Antigravity 共用）
├── .gitignore                # 排除模型權重、音檔與敏感設定
├── .env.example              # 環境變數範本
├── .env                      # 本機實際環境變數（不進 Git）
├── Dockerfile                # CUDA 12.8 + PyTorch cu128 客製映像檔
├── docker-compose.yml        # 容器編排與 Healthcheck
├── pyproject.toml            # 本機測試腳本依賴（uv 管理）
├── uv.lock
├── checkpoints/              # Fish Speech V1.5 模型權重（Volume 掛載）
├── ref_audio/                # 參考乾聲與逐字稿
├── output/                   # 生成的語音輸出
└── scripts/
    ├── init_assets.py        # 下載模型權重、檢查參考音
    └── verify_tts.py         # 呼叫 API 合成繁體中文並自動驗收
```

### 3.3 建立 AI 開發規範檔（`CLAUDE.md`）

```markdown
# Project Rules: TTS Server (Fish Speech V1.5)

## 1. Architecture & Environment Constraints
- **Target Hardware:** NVIDIA RTX 5070 Ti (Blackwell `sm_120`). Container PyTorch MUST be 2.7+ built for CUDA 12.8 (`cu128`).
- **Pinned Upstream:** Fish Speech is pinned to git tag `v1.5.1`. Do not switch to `main` (different architecture, incompatible CLI and checkpoints).
- **Portability:** Runs on Windows WSL 2 now, migrates to standalone Ubuntu Server later. Use relative paths (`./`) in `docker-compose.yml` and lowercase `snake_case` filenames.
- **Stateless Containers:** Never bake model weights or audio files into Docker images. Mount `./checkpoints`, `./ref_audio`, and `./output`.

## 2. Coding & AI Collaboration Guidelines
- **Keep It Simple:** Concise, single-responsibility scripts. No unnecessary abstraction layers.
- **Unified API Interface:** Client scripts talk to the server only via HTTP (`http://127.0.0.1:${TTS_PORT}/v1/tts`), never via shared temp files.
- **Step-by-Step Verification:** Verify each component before moving on. Check `docker compose logs` when debugging server errors.

## 3. Security & Execution Boundaries
- **Allowed Scope:** Create/edit files and run `docker compose` or `uv run` only inside `~/docker-stacks/tts/`.
- **Prohibited Actions:** Do NOT modify WSL system configs or host files outside the project, and never read or print `.env` secret values.
```

讓 Antigravity 共用同一份規則：

```bash
mkdir -p .antigravity && ln -sf ../CLAUDE.md .antigravity/rules.md
```

> ⚠️ Antigravity 實際讀取的規則路徑**未經查證**，請以 Antigravity 官方文件為準後再調整連結位置。

### 3.4 建立 `.gitignore` 與 `.env.example`

`.gitignore`：

```gitignore
.env
.venv/
__pycache__/
*.pyc
checkpoints/
ref_audio/*.wav
ref_audio/*.mp3
output/*
!output/.gitkeep
```

`.env.example`：

```dotenv
TTS_PORT=8080
TZ=Asia/Taipei
# 選填：Hugging Face Read Token（加速下載或避免限流）
HF_TOKEN=
```

建立實際環境檔（`HF_TOKEN` 請自行填入，勿提交、勿貼到對話中）：

```bash
cp .env.example .env
touch output/.gitkeep
```

---

## 四、Stage 3：支援 RTX 5070 Ti 的容器建置

### 4.1 Dockerfile

設計重點：
- **鎖定 `v1.5.1`：** Fish Speech 的 `main` 已是新架構（v2 起改用 Dual-AR + ModifiedDAC），V1.5 的啟動參數與權重格式不相容。
- **不使用 `[stable]` extra：** 它會將 torch 限制在 `<=2.4.1`，該版本不支援 `sm_120`。
- **使用獨立 venv：** Ubuntu 24.04 的系統 Python 受 PEP 668 保護，直接 `pip install` 會被拒絕。

```dockerfile
FROM nvidia/cuda:12.8.0-base-ubuntu24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# 系統依賴：git（拉原始碼）、ffmpeg/libsox（音訊處理）、portaudio/alsa（pyaudio 編譯需要）、curl（healthcheck）
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git curl ffmpeg libsox-dev build-essential cmake \
    portaudio19-dev libasound2-dev \
    && rm -rf /var/lib/apt/lists/*

# 從官方映像檔取得 uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# 建立獨立 venv（避開 PEP 668），由 uv 自動下載 Python 3.12
RUN uv venv /opt/venv --python 3.12

WORKDIR /app

# 鎖定 1.5 系列最後一版
RUN git clone --depth 1 --branch v1.5.1 https://github.com/fishaudio/fish-speech.git .

# 先安裝支援 Blackwell (sm_120) 的 cu128 版 PyTorch
RUN uv pip install --no-cache "torch>=2.7" "torchaudio>=2.7" \
    --index-url https://download.pytorch.org/whl/cu128

# 再安裝 Fish Speech 本體（不加 [stable]，避免 torch 被降版）
RUN uv pip install --no-cache -e .

# 建置期檢查：確認 torch 仍是 CUDA 12.8 版本，沒有被依賴解析換掉
RUN python -c "import torch; print('torch', torch.__version__, 'cuda', torch.version.cuda); assert torch.version.cuda and torch.version.cuda.startswith('12.8')"

EXPOSE 8080

CMD ["python", "-m", "tools.api_server", \
     "--listen", "0.0.0.0:8080", \
     "--llama-checkpoint-path", "checkpoints/fish-speech-1.5", \
     "--decoder-checkpoint-path", "checkpoints/fish-speech-1.5/firefly-gan-vq-fsq-8x1024-21hz-generator.pth", \
     "--decoder-config-name", "firefly_gan_vq"]
```

> - `--listen` 預設是 `127.0.0.1:8080`，容器內**必須**改為 `0.0.0.0` 才能從主機連線。
> - 選用參數：`--compile`（融合 CUDA kernel 大幅加速，但首次編譯較久，且在 `sm_120` 上需實測）、`--half`（僅不支援 bf16 的 GPU 需要，5070 Ti 不需要）。

### 4.2 `docker-compose.yml`

```yaml
services:
  fish-speech-api:
    build:
      context: .
      dockerfile: Dockerfile
    image: local/fish-speech-cu128:1.5.1
    container_name: tts-fish-speech
    restart: unless-stopped
    shm_size: "4gb"
    environment:
      - TZ=${TZ:-Asia/Taipei}
    volumes:
      - ./checkpoints:/app/checkpoints
      - ./ref_audio:/app/ref_audio
      - ./output:/app/output
    ports:
      - "${TTS_PORT:-8080}:8080"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8080/v1/health"]
      interval: 15s
      timeout: 5s
      retries: 10
      start_period: 60s
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
```

### 4.3 容器啟動後確認 GPU 架構

```bash
docker compose exec fish-speech-api python -c "import torch; print(torch.cuda.get_device_name(0)); print(torch.cuda.get_arch_list())"
```

輸出的清單中必須包含 `sm_120`，否則推論時會出現 `no kernel image is available` 錯誤。

---

## 五、Stage 4：素材準備、啟動與音訊驗收

### 5.1 初始化本機 uv 環境

```bash
uv init --bare
uv add requests soundfile numpy huggingface-hub python-dotenv
```

### 5.2 準備參考音（必須手動）

Hugging Face 權重庫中**沒有**任何範例音檔，請自行準備：

| 檔案 | 內容 |
| :--- | :--- |
| `ref_audio/sample_ja.wav` | 5～10 秒日文角色乾聲（單人、無背景音樂、無混響） |
| `ref_audio/sample_ja.txt` | 與音檔**一字不差**的日文逐字稿（UTF-8） |

> 逐字稿與音檔內容不一致時，克隆品質會明顯下降，這是 Zero-shot 品質最常見的問題來源。

### 5.3 `scripts/init_assets.py`

下載模型權重並檢查參考音是否就緒：

```python
import os
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import snapshot_download

load_dotenv()
hf_token = os.getenv("HF_TOKEN") or None


def main() -> None:
    ckpt_dir = Path("checkpoints/fish-speech-1.5")
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    print("[1/2] 下載 Fish Speech V1.5 模型權重（約 1.47 GB）...")
    snapshot_download(
        repo_id="fishaudio/fish-speech-1.5",
        local_dir=str(ckpt_dir),
        token=hf_token,
    )

    # 確認解碼器權重存在（API 啟動參數會直接引用此檔名）
    decoder = ckpt_dir / "firefly-gan-vq-fsq-8x1024-21hz-generator.pth"
    assert decoder.exists(), f"找不到解碼器權重：{decoder}"

    print("[2/2] 檢查參考音...")
    ref_wav = Path("ref_audio/sample_ja.wav")
    ref_txt = Path("ref_audio/sample_ja.txt")
    missing = [str(p) for p in (ref_wav, ref_txt) if not p.exists()]
    if missing:
        print(f"⚠️ 尚未準備參考音：{', '.join(missing)}（請參考手冊 5.2）")
    else:
        print("✅ 參考音已就緒")

    print("✅ 資產初始化完成")


if __name__ == "__main__":
    main()
```

### 5.4 `scripts/verify_tts.py`

發送跨語言合成請求（日文音色 → 繁體中文），並自動檢查檔案大小、時長與音量：

```python
import base64
import os
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from dotenv import load_dotenv

load_dotenv()
PORT = os.getenv("TTS_PORT", "8080")
API_URL = f"http://127.0.0.1:{PORT}/v1/tts"


def verify_audio_file(wav_path: Path) -> None:
    assert wav_path.exists(), f"驗收失敗：找不到輸出檔案 {wav_path}"
    file_size = wav_path.stat().st_size
    assert file_size > 50 * 1024, f"驗收失敗：檔案過小 ({file_size} bytes)，可能為壞檔"

    data, samplerate = sf.read(str(wav_path))
    duration = len(data) / samplerate
    rms = float(np.sqrt(np.mean(np.square(data))))

    print("📊 音訊驗收報告：")
    print(f"   - 檔案大小：{file_size / 1024:.1f} KB")
    print(f"   - 採樣率：{samplerate} Hz")
    print(f"   - 音訊長度：{duration:.2f} 秒")
    print(f"   - 音量振幅 (RMS)：{rms:.4f}")

    assert 1.5 <= duration <= 30.0, f"驗收失敗：音訊長度異常 ({duration:.2f}s)"
    assert rms > 0.005, f"驗收失敗：音量過低或為全靜音 (RMS={rms:.4f})"
    print("🎉 驗收通過：已生成可播放的語音檔案（內容正確性請人工試聽）")


def main() -> None:
    ref_wav = Path("ref_audio/sample_ja.wav")
    ref_txt = Path("ref_audio/sample_ja.txt")
    out_wav = Path("output/test_output.wav")

    if not ref_wav.exists() or not ref_txt.exists():
        raise FileNotFoundError("請先準備 ref_audio/sample_ja.wav 與 sample_ja.txt（手冊 5.2）")

    # 伺服器端會將長度 > 255 的字串視為 base64 自動解碼
    payload = {
        "text": "測試成功！這是透過本地自架伺服器生成的跨語言繁體中文語音。",
        "references": [
            {
                "audio": base64.b64encode(ref_wav.read_bytes()).decode("utf-8"),
                "text": ref_txt.read_text(encoding="utf-8").strip(),
            }
        ],
        "format": "wav",
        "streaming": False,
        "normalize": True,
    }

    print("🚀 正在發送跨語言 TTS 合成請求...")
    # 首次請求包含模型暖機，給較寬裕的逾時
    resp = requests.post(API_URL, json=payload, timeout=180)
    resp.raise_for_status()

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    out_wav.write_bytes(resp.content)
    verify_audio_file(out_wav)


if __name__ == "__main__":
    main()
```

### 5.5 API 參考（v1.5.1）

| 路由 | 方法 | 用途 |
| :--- | :--- | :--- |
| `/v1/health` | GET / POST | 健康檢查，回傳 `{"status": "ok"}` |
| `/v1/tts` | POST | 文字轉語音（接受 `application/json` 或 `application/msgpack`） |
| `/v1/asr` | POST | 語音辨識（需以 `--load-asr-model` 啟動） |

`/v1/tts` 常用欄位：`text`、`references[{audio, text}]`、`reference_id`、`format`（`wav`/`pcm`/`mp3`）、`streaming`（僅 `wav` 可用）、`normalize`、`chunk_length`（100–300）、`temperature`、`top_p`、`repetition_penalty`、`seed`。

---

## 六、一鍵啟動與日常開發 SOP

### 6.1 首次啟動流程

在 Ubuntu 的 `~/docker-stacks/tts/` 下依序執行：

```bash
# 1. 下載模型權重並檢查參考音
uv run scripts/init_assets.py

# 2. 建置映像檔並於背景啟動
docker compose up -d --build

# 3. 觀察啟動日誌（確認模型載入 VRAM 且無 CUDA 錯誤），Ctrl+C 離開
docker compose logs -f

# 4. 確認健康狀態為 healthy
docker compose ps

# 5. 執行合成與驗收
uv run scripts/verify_tts.py
```

### 6.2 VS Code + Claude Code 協作指令範例

在 WSL Remote 視窗中對 Claude Code 下達：

> 「請閱讀 CLAUDE.md，檢查專案檔案並執行 `docker compose up -d --build`，透過 `docker compose logs` 確認服務啟動狀態，最後執行 `uv run scripts/verify_tts.py`，驗證產出可用的 `output/test_output.wav`。」

### 6.3 遷移至獨立 Linux 伺服器

1. 新主機安裝 NVIDIA 驅動、Docker Engine 與 **NVIDIA Container Toolkit**。
2. `git clone <倉庫網址>`。
3. 以 `scp` 或外接硬碟將 `checkpoints/` 與 `ref_audio/` 複製到專案目錄。
4. `cp .env.example .env`（填入必要值），執行 `docker compose up -d --build`。

---

## 七、已知風險與待實測項目

| # | 項目 | 說明 / 對策 |
| :--- | :--- | :--- |
| 1 | **PyTorch 2.7+ 與 V1.5 程式碼相容性** | V1.5 原本以 torch ≤ 2.4.1 開發，搭配 2.7+ 可能出現 API 棄用警告或錯誤，需實際建置驗證 |
| 2 | **`numpy<=1.26.4` 等舊版鎖定** | 與 Python 3.12 / torch 2.7 的相容性需建置時確認 |
| 3 | **跨語言口音** | 日文參考音生成中文通常帶日文腔，屬模型特性，非部署問題 |
| 4 | **繁體中文文字** | 模型訓練資料以簡體為主，繁體字發音正確率需實測 |
| 5 | **驗收強度** | 目前只檢查時長與音量，無法判斷內容是否念對；後續可加入 Whisper 辨識比對 |
| 6 | **模型授權** | CC-BY-NC-SA-4.0，僅限非商業用途；使用他人聲音請注意肖像與聲音權 |
| 7 | **權重檔格式** | `model.pth` 為 pickle 格式（HF 掃描標示為 Suspicious），僅從官方 repo 下載 |
| 8 | **Antigravity 規則路徑** | `.antigravity/rules.md` 未經查證 |

---

## 八、與原稿（TTS.txt）的主要修正

| 項目 | 原稿 | 修正後 |
| :--- | :--- | :--- |
| Fish Speech 版本 | `git clone --depth 1`（拉到 main 最新版，已非 V1.5） | 鎖定 `--branch v1.5.1` |
| Python 安裝 | 系統 Python + `UV_SYSTEM_PYTHON`（觸發 PEP 668） | `uv venv /opt/venv --python 3.12` |
| torch 版本保護 | 無 | 不使用 `[stable]` extra，並加入建置期 CUDA 版本檢查 |
| pyaudio 編譯依賴 | 缺 | 加入 `portaudio19-dev`、`libasound2-dev` |
| 範例參考音 | 從 HF 下載不存在的 `docs/en/audios/ref_sample.wav` | 改為手動準備，腳本僅檢查是否存在 |
| 網址格式 | 被轉成 `[url](url)` 導致程式碼無法執行 | 全部改回純文字網址 |
| Markdown 結構 | code fence 遺失 | 重新整理 |
| WSL 預設發行版 | 未提及 | 加入 `wsl --set-default Ubuntu-26.04` |
| Git 身分 | 未提及 | 加入 `git config --global` |
| API 逾時 | 60 秒 | 180 秒（含首次暖機） |
| Healthcheck `start_period` | 30 秒 | 60 秒（權重載入較久） |
| `uv init` | 會產生多餘的 `main.py` | 改用 `uv init --bare` |
