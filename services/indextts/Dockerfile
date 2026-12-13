# IndexTTS-2.5 推論映像檔（RTX 5070 Ti / Blackwell sm_120）
# 權重、參考音、輸出與服務程式碼皆以 volume 掛載，不打包進映像檔
FROM nvidia/cuda:12.8.0-runtime-ubuntu24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON=3.11 \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    USE_MODELSCOPE=false

# 系統依賴：git（取原始碼）、ffmpeg/libsndfile1（音訊）、build-essential（少數套件需編譯）、curl（healthcheck）
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git ffmpeg libsndfile1 curl build-essential \
    && rm -rf /var/lib/apt/lists/*

# uv 版本與本機一致
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /usr/local/bin/

# 鎖定上游 commit（main，含 v2.5.0 之後的音質修正；見 docs/tts_project_plan.md 第七章）
ARG INDEXTTS_COMMIT=d9e41aac89fd00b3d71497fddb287b7f24613712
RUN git clone https://github.com/index-tts/index-tts.git /opt/index-tts \
    && git -C /opt/index-tts checkout --quiet ${INDEXTTS_COMMIT}

WORKDIR /opt/index-tts

# 依上游 uv.lock 安裝；不加 --all-extras（DeepSpeed 需要 nvcc，runtime 映像檔沒有）
RUN uv sync --frozen --no-dev

ENV PATH="/opt/index-tts/.venv/bin:$PATH"

# 建置期檢查：建置時沒有 GPU，get_arch_list() 會回傳空清單，改讀編譯時的架構旗標
RUN python -c "import torch; flags = torch._C._cuda_getArchFlags(); print('torch', torch.__version__, 'cuda', torch.version.cuda, 'arch', flags); assert torch.version.cuda.startswith('12.8'), 'torch 不是 cu128 版'; assert 'sm_120' in flags, '缺少 sm_120'"

# 上游把文字正規化規則快取寫在套件目錄（root 擁有），容器以一般使用者執行時無法建立：
# 建置時先產生（這是規則編譯結果，不是模型權重）
COPY prewarm.py /tmp/prewarm.py
RUN python /tmp/prewarm.py

# HTTP API（server.py）用；放在最後一層，改版時不必重建前面的大型層
RUN uv pip install --python /opt/index-tts/.venv/bin/python "fastapi==0.168.0" "uvicorn==0.56.0" \
    && python -c "import fastapi, uvicorn, torch; print('fastapi', fastapi.__version__, 'uvicorn', uvicorn.__version__, 'torch', torch.__version__)"

WORKDIR /app

# 預設啟動 API；批次產出仍可用 docker compose exec 執行 synth.py
CMD ["uvicorn", "server:app", "--app-dir", "/app/service", "--host", "0.0.0.0", "--port", "8000"]
