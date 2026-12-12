"""驗收 output/ 內的合成語音：檔案存在、大小、時長、音量、削波。

用法：
    uv run scripts/verify_all.py              # 等同 --mode all
    uv run scripts/verify_all.py --mode tw

目前檢查已產生的檔案；之後 API 版完成時，再加入呼叫 /v1/tts 的模式。
只能確認「檔案可播放且不是靜音」，發音、口音與聲線相似度需人工試聽。
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"

# mode → (檔名, 說明)；tw 若走備案（授權 B），改檢查 fallback 檔
TARGETS = {
    "ja": [("01_ja_to_ja.wav", "需求 1：日文女聲 → 日文（IndexTTS）")],
    "ja2zh": [("02_ja_to_zh.wav", "需求 2：日文女聲 → 中文（IndexTTS）")],
    "tw": [("03_tw_to_tw.wav", "需求 3：台灣女聲 → 台灣華語（BreezyVoice）")],
}
TW_FALLBACK = "03_tw_to_tw_fallback_indextts.wav"

MIN_BYTES = 50 * 1024
DURATION_RANGE = (1.5, 30.0)
MIN_RMS = 0.005
MAX_CLIP_RATIO = 0.001  # 滿幅取樣點超過 0.1% 視為削波失真


def check(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "找不到檔案"
    size = path.stat().st_size
    data, sr = sf.read(str(path), always_2d=True)
    mono = data.mean(axis=1)
    duration = len(mono) / sr
    rms = float(np.sqrt(np.mean(np.square(mono)))) if len(mono) else 0.0
    peak = float(np.max(np.abs(mono))) if len(mono) else 0.0
    clip = float(np.mean(np.abs(mono) >= 0.999)) if len(mono) else 0.0
    problems = []
    if size <= MIN_BYTES:
        problems.append(f"檔案過小（{size} bytes）")
    if not DURATION_RANGE[0] <= duration <= DURATION_RANGE[1]:
        problems.append(f"時長異常（{duration:.2f} 秒）")
    if rms <= MIN_RMS:
        problems.append(f"音量過低或靜音（RMS {rms:.4f}）")
    if clip > MAX_CLIP_RATIO:
        problems.append(f"削波失真（{clip:.2%} 取樣點滿幅）")
    detail = (
        f"{size / 1024:.0f} KB、{sr} Hz、{duration:.2f} 秒、RMS {rms:.4f}、峰值 {peak:.3f}、削波 {clip:.2%}"
    )
    if problems:
        return False, detail + "；" + "；".join(problems)
    return True, detail


def main() -> int:
    parser = argparse.ArgumentParser(description="驗收合成語音")
    parser.add_argument("--mode", choices=["ja", "ja2zh", "tw", "all"], default="all")
    parser.add_argument("--candidates", action="store_true", help="改為檢查 output/candidates/ 內所有候選產出")
    args = parser.parse_args()

    if args.candidates:
        files = sorted((OUTPUT / "candidates").glob("*.wav"))
        if not files:
            print("❌ output/candidates/ 內沒有 wav 檔")
            return 1
        all_ok = True
        for path in files:
            ok, detail = check(path)
            all_ok &= ok
            print(f"{'✅' if ok else '❌'} {path.relative_to(ROOT)}\n   {detail}")
        print("🎉 候選產出全部通過（請人工試聽比較）" if all_ok else "❌ 部分候選未通過")
        return 0 if all_ok else 1

    modes = list(TARGETS) if args.mode == "all" else [args.mode]
    all_ok = True
    for mode in modes:
        for name, desc in TARGETS[mode]:
            path = OUTPUT / name
            if mode == "tw" and not path.is_file() and (OUTPUT / TW_FALLBACK).is_file():
                path, desc = OUTPUT / TW_FALLBACK, desc + "【備案：IndexTTS 替代版】"
            ok, detail = check(path)
            all_ok &= ok
            print(f"{'✅' if ok else '❌'} {path.relative_to(ROOT)}  {desc}\n   {detail}")
            k48 = OUTPUT / "48k" / path.name
            if path.is_file():
                print(f"   48 kHz 版本：{'有' if k48.is_file() else '尚未轉檔'}（{k48.relative_to(ROOT)}）")

    print("🎉 驗收通過（內容與口音請人工試聽）" if all_ok else "❌ 驗收未通過")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
