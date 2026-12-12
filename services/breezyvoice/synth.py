"""BreezyVoice 推論封裝。

synthesize() 是唯一的推論入口，介面與 services/indextts/synth.py 相同：
現在由 CLI 呼叫，之後的 server.py 直接 import 同一個函式。

用法（在容器內）：
    python /app/service/synth.py --jobs /app/service/jobs/stage4.json
    python /app/service/synth.py --text "..." --ref /app/ref_audio/tw_sample.wav \
        --ref-text-file /app/ref_audio/tw_sample.txt --out /app/output/x.wav
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

MODEL_DIR = os.environ.get("BREEZYVOICE_MODEL_DIR", "/app/checkpoints/breezyvoice")
# g2pW 多音字模型：首次使用時自動下載到掛載目錄，之後重複使用
G2PW_DIR = os.environ.get("G2PW_MODEL_DIR", "/app/checkpoints/g2pw/G2PWModel")
LANGS = ("zh",)

_si = None
_cosyvoice = None
_g2pw = None


def load_model():
    """載入 CosyVoice 模型與 g2pW 轉換器（只載入一次）。"""
    global _si, _cosyvoice, _g2pw
    if _cosyvoice is None:
        import single_inference as si  # 上游推論模組，位於 /opt/breezyvoice

        Path(G2PW_DIR).parent.mkdir(parents=True, exist_ok=True)
        _si = si
        _cosyvoice = si.CustomCosyVoice(MODEL_DIR)
        _g2pw = si.G2PWConverter(model_dir=G2PW_DIR)
    return _si, _cosyvoice, _g2pw


def synthesize(text: str, ref_wav: str, out_path: str, lang: str = "zh", ref_text: str | None = None, **options) -> Path:
    """合成一段語音並寫入 out_path（22050 Hz）。

    ref_text 為參考音逐字稿，必須提供：未提供時上游會改用 Whisper 自動辨識，
    除了品質較差，還會在執行時另外下載模型。
    支援注音標記，例如「好[:ㄏㄠ3]」。
    """
    if lang not in LANGS:
        raise ValueError(f"BreezyVoice 只支援 {LANGS}，收到 {lang!r}")
    if not Path(ref_wav).is_file():
        raise FileNotFoundError(f"找不到參考音：{ref_wav}")
    if not ref_text:
        raise ValueError("BreezyVoice 需要參考音逐字稿（ref_text）")
    if options:
        print(f"[synth] 提醒：BreezyVoice 目前不支援額外參數，已忽略 {sorted(options)}")

    si, cosyvoice, g2pw = load_model()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    si.single_inference(str(ref_wav), text, str(out), cosyvoice, g2pw, ref_text)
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


def _ref_text(job: dict) -> str | None:
    if job.get("ref_text"):
        return job["ref_text"]
    if job.get("ref_text_file"):
        return Path(job["ref_text_file"]).read_text(encoding="utf-8").strip()
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="BreezyVoice 合成")
    parser.add_argument("--jobs", help="JSON 工作清單：[{text, lang, ref, ref_text|ref_text_file, out}, ...]")
    parser.add_argument("--text")
    parser.add_argument("--ref", help="參考音 wav")
    parser.add_argument("--ref-text", help="參考音逐字稿")
    parser.add_argument("--ref-text-file", help="參考音逐字稿檔案")
    parser.add_argument("--out", help="輸出 wav")
    args = parser.parse_args()

    if args.jobs:
        jobs = json.loads(Path(args.jobs).read_text(encoding="utf-8"))
    elif args.text and args.ref and args.out and (args.ref_text or args.ref_text_file):
        jobs = [{"text": args.text, "lang": "zh", "ref": args.ref, "ref_text": args.ref_text,
                 "ref_text_file": args.ref_text_file, "out": args.out}]
    else:
        parser.error("請提供 --jobs，或同時提供 --text --ref --out 與 --ref-text / --ref-text-file")

    t0 = time.perf_counter()
    load_model()
    print(f"[synth] 模型載入 {time.perf_counter() - t0:.1f} 秒")

    failed = 0
    for i, job in enumerate(jobs, 1):
        t = time.perf_counter()
        try:
            out = synthesize(job["text"], job["ref"], job["out"], job.get("lang", "zh"), _ref_text(job),
                             **job.get("options", {}))
            print(f"[synth] ({i}/{len(jobs)}) ✅ {out}（{time.perf_counter() - t:.1f} 秒）")
        except Exception as e:  # 單一工作失敗不中斷其他工作
            failed += 1
            print(f"[synth] ({i}/{len(jobs)}) ❌ {job.get('out')}：{e!r}")

    print(f"[synth] {_vram_report()}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
