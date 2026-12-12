"""檢查合成結果：削波比例、音量，以及用 Whisper 辨識內容（AI 無法試聽時的客觀檢查）。

用法（在容器內）：
    python /app/service/inspect_output.py /app/output/01_ja_to_ja.wav:ja /app/output/02_ja_to_zh.wav:zh
"""

import sys

import numpy as np
import soundfile as sf
import whisper

model = whisper.load_model("small", download_root="/app/checkpoints/whisper")

for arg in sys.argv[1:]:
    path, lang = arg.rsplit(":", 1)
    y, sr = sf.read(path, always_2d=True)
    y = y.mean(axis=1)
    clip = float(np.mean(np.abs(y) >= 0.999))
    rms = float(np.sqrt(np.mean(y**2)))
    # 有聲段的平均音量（dBFS），排除靜音段
    frames = y[: len(y) // 1024 * 1024].reshape(-1, 1024)
    frame_db = 20 * np.log10(np.sqrt((frames**2).mean(axis=1)) + 1e-9)
    voiced_db = float(np.mean(frame_db[frame_db > -40])) if np.any(frame_db > -40) else -99
    text = model.transcribe(path, language=lang, fp16=True)["text"].strip()
    print(f"== {path}")
    print(f"   {len(y) / sr:.2f} 秒、{sr} Hz、RMS {rms:.3f}、削波比例 {clip:.2%}、有聲段平均 {voiced_db:.1f} dBFS")
    print(f"   Whisper（{lang}）：{text}")
