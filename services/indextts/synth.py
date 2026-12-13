"""IndexTTS-2.5 推論封裝。

synthesize() 是唯一的推論入口：CLI 與 server.py 共用同一個函式。

用法（在容器內）：
    python /app/service/synth.py --jobs /app/service/jobs/stage3.json
    python /app/service/synth.py --text "..." --lang ja --ref /app/ref_audio/ja_sample.wav --out /app/output/x.wav
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

MODEL_DIR = os.environ.get("INDEXTTS_MODEL_DIR", "/app/checkpoints/indextts-2.5")
LANGS = ("ja", "zh", "zhen", "en", "es")

_tts = None


def load_model(model_dir: str = MODEL_DIR):
    """載入模型（只載入一次，之後重複使用）。"""
    global _tts
    if _tts is None:
        from indextts.infer_v2_5 import IndexTTS2

        _tts = IndexTTS2(
            cfg_path=os.path.join(model_dir, "config.yaml"),
            model_dir=model_dir,
            use_bf16=True,
            use_cuda_kernel=False,  # 自訂 CUDA kernel 需 nvcc 編譯，runtime 映像檔沒有
            use_torch_compile=False,
            use_qwen_emo=False,  # 不使用文字情緒控制，省 VRAM
        )
    return _tts


def is_loaded() -> bool:
    return _tts is not None


def unload_model() -> None:
    """釋放模型與 VRAM（API 閒置時呼叫）；下次 load_model() 會重新載入。"""
    global _tts
    if _tts is None:
        return
    import gc

    import torch

    _tts = None
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def synthesize(text: str, ref_wav: str, out_path: str, lang: str, ref_text: str | None = None, **options) -> Path:
    """合成一段語音並寫入 out_path。

    ref_text 為兩個引擎的統一介面而保留；IndexTTS 只需參考音，不使用逐字稿。
    options 直接傳給 IndexTTS2.infer()（例如 interval_silence、max_text_tokens_per_segment）。
    """
    if lang not in LANGS:
        raise ValueError(f"不支援的語言 {lang!r}，可用：{', '.join(LANGS)}")
    if not Path(ref_wav).is_file():
        raise FileNotFoundError(f"找不到參考音：{ref_wav}")

    tts = load_model()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tts.infer(spk_audio_prompt=str(ref_wav), text=text, output_path=str(out), lang=lang, **options)
    if not out.is_file():
        raise RuntimeError(f"推論結束但沒有產生檔案：{out}")
    return out


def _vram_report() -> str:
    import torch

    if not torch.cuda.is_available():
        return "VRAM：無 CUDA"
    gb = 1024**3
    return (
        f"VRAM 峰值：allocated {torch.cuda.max_memory_allocated() / gb:.2f} GB、"
        f"reserved {torch.cuda.max_memory_reserved() / gb:.2f} GB"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="IndexTTS-2.5 合成")
    parser.add_argument("--jobs", help="JSON 工作清單：[{text, lang, ref, out}, ...]")
    parser.add_argument("--text")
    parser.add_argument("--lang", choices=LANGS)
    parser.add_argument("--ref", help="參考音 wav")
    parser.add_argument("--out", help="輸出 wav")
    args = parser.parse_args()

    if args.jobs:
        jobs = json.loads(Path(args.jobs).read_text(encoding="utf-8"))
    elif args.text and args.lang and args.ref and args.out:
        jobs = [{"text": args.text, "lang": args.lang, "ref": args.ref, "out": args.out}]
    else:
        parser.error("請提供 --jobs，或同時提供 --text --lang --ref --out")

    t0 = time.perf_counter()
    load_model()
    print(f"[synth] 模型載入 {time.perf_counter() - t0:.1f} 秒")

    failed = 0
    for i, job in enumerate(jobs, 1):
        t = time.perf_counter()
        try:
            out = synthesize(job["text"], job["ref"], job["out"], job["lang"], **job.get("options", {}))
            print(f"[synth] ({i}/{len(jobs)}) ✅ {out}（{time.perf_counter() - t:.1f} 秒）")
        except Exception as e:  # 單一工作失敗不中斷其他工作
            failed += 1
            print(f"[synth] ({i}/{len(jobs)}) ❌ {job.get('out')}：{e!r}")

    print(f"[synth] {_vram_report()}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
