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
