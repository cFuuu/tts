"""下載兩套模型權重（鎖定 Hugging Face revision）並檢查參考音素材。

用法：
    uv run scripts/init_assets.py              # 下載權重 + 檢查參考音
    uv run scripts/init_assets.py --skip-download  # 只檢查參考音
"""

import argparse
import os
import sys
from pathlib import Path

import soundfile as sf
from dotenv import load_dotenv
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1]

# 版本鎖定值來源：docs/tts_project_plan.md 第七章
MODELS = [
    {
        "name": "IndexTTS-2.5",
        "repo_id": "IndexTeam/IndexTTS-2.5",
        "revision": "c39ce5ba981572cb187443877ff559dfb246ce63",
        "local_dir": "checkpoints/indextts-2.5",
        "expected_files": 22,
        "required": ["config.yaml", "gpt.pth", "s2mel.pth", "codec.pth"],
    },
    {
        "name": "BreezyVoice",
        "repo_id": "MediaTek-Research/BreezyVoice",
        "revision": "e33b502e0ac21c16b0ee0d00df66ac3fa737393d",
        "local_dir": "checkpoints/breezyvoice",
        "expected_files": 154,
        "required": ["llm.pt", "flow.pt", "speech_tokenizer_v1.onnx"],
    },
]

# 參考音：(音檔, 逐字稿)
REF_AUDIO = [
    ("ref_audio/ja_sample.wav", "ref_audio/ja_sample.txt"),
    ("ref_audio/tw_sample.wav", "ref_audio/tw_sample.txt"),
]


def count_files(local_dir: Path) -> int:
    # 排除 huggingface_hub 在 local_dir 內建立的 .cache 中繼資料
    return sum(
        1 for p in local_dir.rglob("*") if p.is_file() and ".cache" not in p.relative_to(local_dir).parts
    )


def download_models(token: str | None) -> bool:
    ok = True
    for i, m in enumerate(MODELS, 1):
        local_dir = ROOT / m["local_dir"]
        local_dir.mkdir(parents=True, exist_ok=True)
        print(f"[{i}/{len(MODELS)}] 下載 {m['name']}（{m['repo_id']} @ {m['revision'][:12]}）...")
        snapshot_download(
            repo_id=m["repo_id"],
            revision=m["revision"],
            local_dir=str(local_dir),
            token=token,
        )

        missing = [f for f in m["required"] if not (local_dir / f).exists()]
        n = count_files(local_dir)
        if missing:
            print(f"  ❌ 缺少必要檔案：{', '.join(missing)}")
            ok = False
        if n != m["expected_files"]:
            print(f"  ⚠️ 檔案數 {n}，預期 {m['expected_files']}")
            ok = False
        if not missing and n == m["expected_files"]:
            print(f"  ✅ 完成，共 {n} 個檔案")
    return ok


def check_ref_audio() -> bool:
    print("檢查參考音...")
    ok = True
    for wav_rel, txt_rel in REF_AUDIO:
        wav, txt = ROOT / wav_rel, ROOT / txt_rel
        if not wav.exists() or not txt.exists():
            missing = [str(p.relative_to(ROOT)) for p in (wav, txt) if not p.exists()]
            print(f"  ⚠️ 尚未準備：{', '.join(missing)}")
            ok = False
            continue
        try:
            info = sf.info(str(wav))
        except RuntimeError as e:
            print(f"  ❌ 無法讀取 {wav_rel}：{e}")
            ok = False
            continue
        text = txt.read_text(encoding="utf-8").strip()
        note = "" if 3.0 <= info.duration <= 15.0 else "（建議 5–10 秒）"
        print(
            f"  ✅ {wav_rel}：{info.duration:.2f} 秒、{info.samplerate} Hz、{info.channels} 聲道{note}；"
            f"逐字稿 {len(text)} 字"
        )
        if not text:
            print(f"  ❌ {txt_rel} 是空的")
            ok = False
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="下載模型權重並檢查參考音")
    parser.add_argument("--skip-download", action="store_true", help="只檢查參考音，不下載權重")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    token = os.getenv("HF_TOKEN") or None  # 不得印出

    models_ok = True if args.skip_download else download_models(token)
    refs_ok = check_ref_audio()  # 缺參考音只警告，不視為失敗

    if not models_ok:
        print("❌ 權重下載或核對失敗")
        return 1
    print("✅ 資產初始化完成" + ("" if refs_ok else "（參考音尚未齊全）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
