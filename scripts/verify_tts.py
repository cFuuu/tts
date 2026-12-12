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
