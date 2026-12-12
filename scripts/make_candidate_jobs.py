"""依 ref_audio/candidates/ 的每位候選人產生合成工作清單，供試聽比較。

用法：
    uv run scripts/make_candidate_jobs.py

產出（output/ 不進 Git）：
    output/candidates/jobs_indextts.json     日文候選：日→日、日→中
    output/candidates/jobs_breezyvoice.json  台灣候選：台灣華語
測試句子取自 services/*/jobs/stage3.json、stage4.json，維持單一來源。
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAND = ROOT / "ref_audio" / "candidates"
OUT = ROOT / "output" / "candidates"
APP = "/app"  # 容器內掛載根目錄


def load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    stage3 = load(ROOT / "services/indextts/jobs/stage3.json")
    stage4 = load(ROOT / "services/breezyvoice/jobs/stage4.json")
    ja_text = next(j["text"] for j in stage3 if j["lang"] == "ja")
    zh_text = next(j["text"] for j in stage3 if j["lang"] == "zh")
    tw_text = stage4[0]["text"]

    OUT.mkdir(parents=True, exist_ok=True)
    indextts, breezy = [], []
    for wav in sorted(CAND.glob("*.wav")):
        cid = wav.stem
        ref = f"{APP}/ref_audio/candidates/{wav.name}"
        if cid.startswith("ja_"):
            indextts += [
                {"text": ja_text, "lang": "ja", "ref": ref, "out": f"{APP}/output/candidates/{cid}__01_ja_to_ja.wav"},
                {"text": zh_text, "lang": "zh", "ref": ref, "out": f"{APP}/output/candidates/{cid}__02_ja_to_zh.wav"},
            ]
        elif cid.startswith("tw_"):
            if not wav.with_suffix(".txt").exists():
                print(f"⚠️ {cid} 沒有逐字稿，BreezyVoice 無法使用，略過")
                continue
            breezy.append({
                "text": tw_text, "lang": "zh", "ref": ref,
                "ref_text_file": f"{APP}/ref_audio/candidates/{cid}.txt",
                "out": f"{APP}/output/candidates/{cid}__03_tw_to_tw.wav",
            })
    for name, jobs in (("jobs_indextts.json", indextts), ("jobs_breezyvoice.json", breezy)):
        (OUT / name).write_text(json.dumps(jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"✅ output/candidates/{name}：{len(jobs)} 個工作")


if __name__ == "__main__":
    main()
