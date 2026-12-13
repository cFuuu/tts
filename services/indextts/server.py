"""IndexTTS-2.5 HTTP API（給 Muse 等外部 AI 代理呼叫）。

啟動（容器內，由 docker-compose 執行）：
    uvicorn server:app --app-dir /app/service --host 0.0.0.0 --port 8000

端點：
    GET  /health   服務狀態（不需驗證）
    GET  /voices   可用語音包（需 Bearer token）
    POST /tts      {"text": "...", "voice": "ja_amitaro_normal", "format": "mp3",
                    "emotion": "happy", "emotion_strength": 0.8} → 音訊（需 Bearer token）

環境變數：
    TTS_API_TOKEN     必填，Bearer token；未設定時所有需驗證的端點回 503
    TTS_IDLE_SECONDS  閒置多久後釋放模型與 VRAM（預設 600 秒）
    TTS_MAX_CHARS     單次文字上限（預設 200 字）
"""

import hmac
import json
import logging
import os
import subprocess
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

import synth

API_TOKEN = os.environ.get("TTS_API_TOKEN", "")
IDLE_SECONDS = int(os.environ.get("TTS_IDLE_SECONDS", "600"))
MAX_CHARS = int(os.environ.get("TTS_MAX_CHARS", "200"))
VOICES: dict = json.loads(Path(__file__).with_name("voices.json").read_text(encoding="utf-8"))
DEFAULT_VOICE = next(k for k, v in VOICES.items() if v.get("default"))
MEDIA = {"mp3": "audio/mpeg", "wav": "audio/wav"}

log = logging.getLogger("tts-api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# 單張 GPU 一次只合成一句：所有推論與卸載都經過這把鎖（其他請求排隊）
_lock = threading.Lock()
_last_used = time.monotonic()


def _idle_watcher() -> None:
    """閒置超過 IDLE_SECONDS 就卸載模型，釋放 VRAM 給其他程式。"""
    interval = max(5, min(30, IDLE_SECONDS // 4))
    while True:
        time.sleep(interval)
        if synth.is_loaded() and time.monotonic() - _last_used > IDLE_SECONDS:
            with _lock:
                if synth.is_loaded() and time.monotonic() - _last_used > IDLE_SECONDS:
                    synth.unload_model()
                    log.info("閒置 %d 秒，已卸載模型", IDLE_SECONDS)


def _restart_on_cuda_error() -> None:
    """CUDA 出錯後同一程序的 GPU 狀態無法復原（之後每次推論都會失敗）：
    回應送出後結束程序，由 docker-compose 的 restart: unless-stopped 重新啟動容器。"""
    global _broken
    _broken = True
    log.error("CUDA 錯誤，2 秒後結束程序以重新啟動")
    threading.Timer(2.0, os._exit, args=(1,)).start()


_broken = False


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not API_TOKEN:
        log.warning("未設定 TTS_API_TOKEN，/voices 與 /tts 將一律回 503")
    threading.Thread(target=_idle_watcher, daemon=True).start()
    yield


# 關閉互動式文件頁面（/docs、/redoc），保留 /openapi.json 供代理讀取介面定義
app = FastAPI(title="TTS API", version="0.1.0", docs_url=None, redoc_url=None, lifespan=lifespan)


def require_token(authorization: str | None = Header(default=None)) -> None:
    if not API_TOKEN:
        raise HTTPException(503, "伺服器未設定 TTS_API_TOKEN")
    expected = f"Bearer {API_TOKEN}".encode()
    if not authorization or not hmac.compare_digest(authorization.encode(), expected):
        raise HTTPException(401, "未授權", headers={"WWW-Authenticate": "Bearer"})


# IndexTTS2 情緒向量的維度順序（順序不可更動，見上游 normalize_emo_vec）
EMOTIONS = ("happy", "angry", "sad", "afraid", "disgusted", "melancholic", "surprised", "calm")
Emotion = Literal["happy", "angry", "sad", "afraid", "disgusted", "melancholic", "surprised", "calm"]


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_CHARS, description=f"要合成的文字，最多 {MAX_CHARS} 字")
    voice: str | None = Field(default=None, description=f"語音包 ID，省略時使用 {DEFAULT_VOICE}")
    format: Literal["mp3", "wav"] = "mp3"
    emotion: Emotion | None = Field(default=None, description="單一情緒；省略時語氣跟隨參考音")
    emotion_strength: float = Field(default=0.8, ge=0.0, le=1.0, description="emotion 的強度 0–1")
    emotion_vector: dict[Emotion, float] | None = Field(
        default=None, description="進階：多種情緒混合，例如 {\"happy\": 0.5, \"surprised\": 0.3}；不可與 emotion 同時使用")


def build_emo_vector(req: TTSRequest) -> list[float] | None:
    """把請求轉成 8 維情緒向量；未指定情緒時回傳 None（語氣跟隨參考音）。"""
    if req.emotion and req.emotion_vector:
        raise HTTPException(422, "emotion 與 emotion_vector 只能擇一")
    if req.emotion:
        weights = {req.emotion: req.emotion_strength}
    elif req.emotion_vector:
        weights = req.emotion_vector
        if any(not 0.0 <= w <= 1.0 for w in weights.values()):
            raise HTTPException(422, "emotion_vector 每個值須介於 0–1")
    else:
        return None
    if not any(weights.values()):
        return None
    return [float(weights.get(e, 0.0)) for e in EMOTIONS]


def encode(raw: Path, fmt: str) -> bytes:
    """響度標準化（-20 LUFS、True Peak -1.5 dB）後編碼成指定格式。"""
    codec = ["-c:a", "libmp3lame", "-b:a", "96k", "-f", "mp3"] if fmt == "mp3" else ["-c:a", "pcm_s16le", "-f", "wav"]
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(raw), "-af", "loudnorm=I=-20:TP=-1.5:LRA=11",
         "-ar", "24000", "-ac", "1", *codec, "pipe:1"],
        capture_output=True, check=True,
    )
    return p.stdout


@app.get("/health", response_model=None)
def health() -> Response | dict:
    if _broken:
        return Response('{"status":"restarting"}', status_code=503, media_type="application/json")
    return {"status": "ok", "model_loaded": synth.is_loaded(), "idle_unload_seconds": IDLE_SECONDS}


@app.get("/voices", dependencies=[Depends(require_token)])
def voices() -> list[dict]:
    # 不回傳參考音路徑或內容：聲音素材不得再散布
    return [
        {"id": k, "lang": v["lang"], "default": bool(v.get("default")),
         "description": v["description"], "credit": v["credit"]}
        for k, v in VOICES.items()
    ]


@app.post("/tts", dependencies=[Depends(require_token)],
          responses={200: {"content": {"audio/mpeg": {}, "audio/wav": {}}}}, response_class=Response)
def tts(req: TTSRequest) -> Response:
    global _last_used
    text = req.text.strip()
    if not text:
        raise HTTPException(422, "text 不可為空白")
    voice_id = req.voice or DEFAULT_VOICE
    voice = VOICES.get(voice_id)
    if voice is None:
        raise HTTPException(404, f"找不到語音包 {voice_id!r}，可用：{', '.join(VOICES)}")
    emo = build_emo_vector(req)

    with tempfile.TemporaryDirectory() as d:
        raw = Path(d) / "raw.wav"
        with _lock:
            cold = not synth.is_loaded()
            t0 = time.perf_counter()
            try:
                options = {}
                if emo is not None:
                    # 沿用上游 WebUI 的作法：依情緒加權修正，且總和不超過 0.8，避免聲音失真
                    options["emo_vector"] = synth.load_model().normalize_emo_vec(emo, apply_bias=True)
                synth.synthesize(text, voice["ref"], str(raw), voice["lang"], **options)
            except Exception as e:
                log.exception("合成失敗（%d 字）", len(text))
                if "CUDA error" in str(e):
                    _restart_on_cuda_error()
                    raise HTTPException(503, "GPU 發生錯誤，服務正在重新啟動，請約 1 分鐘後重試")
                raise HTTPException(500, "合成失敗")
            finally:
                _last_used = time.monotonic()
            elapsed = time.perf_counter() - t0
        data = encode(raw, req.format)

    # 只記錄字數與耗時，不記錄文字內容
    log.info("合成 %d 字，%.1f 秒%s", len(text), elapsed, "（含載入模型）" if cold else "")
    return Response(
        content=data,
        media_type=MEDIA[req.format],
        headers={
            "X-Voice": voice_id,
            "X-Voice-Credit": quote(voice["credit"]),  # header 只能放 ASCII，以 URL 編碼保留日文標註
            "X-Synthesis-Seconds": f"{elapsed:.1f}",
            "X-Model-Cold-Start": str(cold).lower(),
            "X-Emotion": ",".join(f"{e}={w:g}" for e, w in zip(EMOTIONS, emo) if w) if emo else "none",
        },
    )
