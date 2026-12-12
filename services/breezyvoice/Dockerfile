# BreezyVoice 推論映像檔（RTX 5070 Ti / Blackwell sm_120）
# 權重、參考音、輸出與服務程式碼皆以 volume 掛載，不打包進映像檔
FROM nvidia/cuda:12.8.0-cudnn-runtime-ubuntu24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    VIRTUAL_ENV=/opt/venv

# 系統依賴：git（取原始碼）、ffmpeg/libsndfile1（音訊）、build-essential（openai-whisper 等 sdist 需編譯）
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git ffmpeg libsndfile1 curl build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /usr/local/bin/

# 鎖定上游 commit（上游沒有 tag；third_party/ 已收在 repo 內，不需 submodule）
ARG BREEZYVOICE_COMMIT=d592c9d3e8927a0f53f68616387060dcd32a05ea
RUN git clone https://github.com/mtkresearch/BreezyVoice.git /opt/breezyvoice \
    && git -C /opt/breezyvoice checkout --quiet ${BREEZYVOICE_COMMIT}

# Python 3.10 為硬性限制：ttsfrd 只有 cp310 wheel
RUN uv venv /opt/venv --python 3.10
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/opt/breezyvoice:/opt/breezyvoice/third_party/Matcha-TTS"

WORKDIR /opt/breezyvoice

# 上游鎖定 torch 2.3.1（cu118）與 onnxruntime-gpu 1.16.0（CUDA 11），都不支援 sm_120，改裝 CUDA 12 版本；
# deepspeed 推論用不到，移除；openai-whisper 20231117 會把 triton 鎖在 <3 與 torch 2.7 衝突，改用 --no-deps 另裝
# 另外補上上游未鎖、但新版已不相容的間接依賴：
#   ruamel.yaml<0.19：HyperPyYAML 1.2.2 不相容 0.19 的 Loader 介面（缺 max_depth）
#   setuptools<81：Matcha-TTS 執行時需要 pkg_resources，setuptools 81 起已移除
RUN grep -v -E '^(--extra-index-url|torch==|torchaudio==|onnxruntime-gpu|deepspeed|openai-whisper)' requirements.txt \
        > /tmp/requirements.cu128.txt \
    && uv pip install --no-cache -r /tmp/requirements.cu128.txt \
        "torch==2.7.1" "torchaudio==2.7.1" "onnxruntime-gpu==1.23.2" "numpy<2" \
        "ruamel.yaml<0.19" "setuptools<81" \
        --extra-index-url https://download.pytorch.org/whl/cu128 --index-strategy unsafe-best-match

# openai-whisper 20231117 只有 sdist，其 setup.py 需要 pkg_resources；
# 最新 setuptools 已移除 pkg_resources，建置時限制 setuptools<81
RUN echo "setuptools<81" > /tmp/build-constraints.txt \
    && uv pip install --no-cache --no-deps --build-constraints /tmp/build-constraints.txt "openai-whisper==20231117" \
    && uv pip install --no-cache more-itertools tiktoken

# g2pw 依賴 CPU 版 onnxruntime，會覆蓋 GPU 版的同名模組：移除後重裝 GPU 版
RUN (uv pip uninstall onnxruntime || true) \
    && uv pip install --no-cache --reinstall --no-deps "onnxruntime-gpu==1.23.2"

# 建置期檢查：torch 為 cu128 且含 sm_120、onnxruntime 有 CUDA provider、上游推論模組可匯入
RUN python -c "import torch, onnxruntime as ort; flags = torch._C._cuda_getArchFlags(); prov = ort.get_available_providers(); print('torch', torch.__version__, 'cuda', torch.version.cuda, 'arch', flags); print('onnxruntime', ort.__version__, prov); assert torch.version.cuda.startswith('12.8'), 'torch 不是 cu128 版'; assert 'sm_120' in flags, '缺少 sm_120'; assert 'CUDAExecutionProvider' in prov, 'onnxruntime 沒有 CUDA provider'" \
    && python -c "import ttsfrd, g2pw, whisper, single_inference; print('BreezyVoice 模組匯入 OK')" \
    && python -c "import pkg_resources, ruamel.yaml; from cosyvoice.flow.flow_matching import ConditionalCFM; print('ruamel.yaml', ruamel.yaml.__version__, 'flow_matching 匯入 OK')"

WORKDIR /app

CMD ["sleep", "infinity"]
