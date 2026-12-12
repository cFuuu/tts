# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["huggingface-hub", "pandas", "pyarrow", "numpy", "librosa", "soundfile"]
# ///
"""從 Common Voice（CC0）挑選女聲參考音，並下載上游範例音供流程測試。

用法：
    uv run scripts/prepare_ref_audio.py

產出：
    ref_audio/ja_sample.wav / .txt   日文女聲（5–10 秒）
    ref_audio/tw_sample.wav / .txt   台灣華語女聲（5–10 秒）
    ref_audio/examples/*.wav          上游範例音（只用於流程測試）
    ref_audio/SOURCES.md              來源、授權、挑選依據
    logs/ref_audio_candidates.json    候選片段評分明細

AI 無法試聽，女聲判斷以「資料集自填性別」加「基頻中位數 ≥ 165 Hz」雙重確認；
雜訊以音框能量的動態範圍估計。最終聽感仍需使用者確認。
"""

import json
import subprocess
import tarfile
from pathlib import Path

import librosa
import numpy as np
import pandas as pd
import soundfile as sf
from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = ROOT / "ref_audio"
SR = 24000  # 參考音統一取樣率
F0_FEMALE_MIN = 165.0  # 基頻中位數門檻（Hz）
MIN_DR_DB = 25.0  # 動態範圍門檻：語音段與背景段能量差（dB）
TARGET = (5.0, 10.0)  # 目標長度（秒）
MAX_CANDIDATES = 80  # 每種語言最多評分的片段數

# 鎖定資料集 revision
JA = {
    "repo": "fsicoli/common_voice_17_0",
    "revision": "8262c16bf297c87a9cd88c51997c4758ed7a8ba2",
    "tsv": "transcript/ja/test.tsv",
    "durations": "transcript/ja/clip_durations.tsv",
    "tar": "audio/ja/test/ja_test_0.tar",
}
TW = {
    "repo": "OpenFormosa/common_voice_25_zh-TW",
    "revision": "64c9032216e7844283fa95ca10ceca06665fd6f3",
    "parquet": "data/test-00000-of-00001.parquet",
}
EXAMPLES = [
    # (輸出檔名, 網址, 說明)
    (
        "indextts_voice_12_ja.wav",
        "https://huggingface.co/spaces/IndexTeam/IndexTTS-2-Demo/resolve/main/examples/voice_12.wav",
        "IndexTTS 範例（日文）",
    ),
    (
        "indextts_voice_09_zh.wav",
        "https://huggingface.co/spaces/IndexTeam/IndexTTS-2-Demo/resolve/main/examples/voice_09.wav",
        "IndexTTS 範例（中文）",
    ),
    (
        "breezyvoice_example.wav",
        "https://raw.githubusercontent.com/mtkresearch/BreezyVoice/d592c9d3e8927a0f53f68616387060dcd32a05ea/data/example.wav",
        "BreezyVoice 範例（台灣華語）",
    ),
]
BREEZY_EXAMPLE_TEXT = (
    "在密碼學中，加密是將明文資訊改變為難以讀取的密文內容，使之不可讀的方法。"
    "只有擁有解密方法的對象,經由解密過程才能將密文還原為正常可讀的內容。"
)


def decode(data: bytes) -> np.ndarray:
    """以 ffmpeg 將任意格式（mp3 等）解碼為單聲道 float32。"""
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"],
        input=data,
        capture_output=True,
        check=True,
    )
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def analyze(y: np.ndarray) -> dict:
    """裁掉首尾靜音並計算基頻、動態範圍、削波比例。"""
    y, _ = librosa.effects.trim(y, top_db=35)
    dur = len(y) / SR
    if dur < 1.0:
        return {"ok": False, "duration": dur}
    f0, voiced, _ = librosa.pyin(y, fmin=70, fmax=500, sr=SR, frame_length=2048)
    f0_med = float(np.nanmedian(f0[voiced])) if np.any(voiced) else 0.0
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0] + 1e-9
    dr_db = float(20 * np.log10(np.percentile(rms, 95) / np.percentile(rms, 10)))
    clip = float(np.mean(np.abs(y) > 0.99))
    return {"ok": True, "y": y, "duration": dur, "f0": f0_med, "dr_db": dr_db, "clip": clip}


def score_ok(a: dict) -> bool:
    return a["ok"] and a["f0"] >= F0_FEMALE_MIN and a["dr_db"] >= MIN_DR_DB and a["clip"] < 0.001


def density(clips: list[dict]) -> float:
    """語速密度：每秒字數。停頓多、念得慢的片段給克隆的資訊較少。"""
    return sum(len(c["sentence"].strip()) for c in clips) / sum(c["duration"] for c in clips)


def build_sample(clips: list[dict], joiner: str) -> tuple[np.ndarray, str, list[dict]] | None:
    """在「單一片段」與「同一說話者的兩段（中間 0.3 秒靜音）」中，挑長度 5–10 秒、
    語速密度最高者；雜訊程度（動態範圍）為次要依據。"""
    lo, hi = TARGET
    options = [[c] for c in clips if lo <= c["duration"] <= hi]
    by_spk: dict[str, list[dict]] = {}
    for c in clips:
        by_spk.setdefault(c["client_id"], []).append(c)
    for spk_clips in by_spk.values():
        for i in range(len(spk_clips)):
            for j in range(i + 1, len(spk_clips)):
                a, b = spk_clips[i], spk_clips[j]
                if lo <= a["duration"] + b["duration"] + 0.3 <= hi:
                    options.append([a, b])
    if not options:
        return None
    best = max(options, key=lambda o: density(o) * 10 + min(c["dr_db"] for c in o) * 0.5)
    if len(best) == 1:
        return best[0]["y"], best[0]["sentence"].strip(), best
    a, b = best
    gap = np.zeros(int(SR * 0.3), dtype=np.float32)
    first = a["sentence"].rstrip()
    # 第一句已有句尾標點時不再加連接符號，避免出現「？，」這類重複標點
    sep = "" if first and first[-1] in "。．.！!？?、，,…" else joine
    text = first + sep + b["sentence"].strip()
    return np.concatenate([a["y"], gap, b["y"]]), text, best


def is_female(g) -> bool:
    return isinstance(g, str) and g.lower().startswith("female")


def load_ja() -> list[dict]:
    dl = lambda f: hf_hub_download(JA["repo"], f, repo_type="dataset", revision=JA["revision"])
    df = pd.read_csv(dl(JA["tsv"]), sep="\t", quoting=3, dtype=str)
    dur = pd.read_csv(dl(JA["durations"]), sep="\t", dtype=str)
    df = df.merge(dur.rename(columns={"clip": "path"}), on="path", how="left")
    df["duration_ms"] = pd.to_numeric(df["duration[ms]"], errors="coerce")
    df["up_votes"] = pd.to_numeric(df["up_votes"], errors="coerce").fillna(0)
    df["down_votes"] = pd.to_numeric(df["down_votes"], errors="coerce").fillna(0)
    df = df[df["gender"].map(is_female) & (df["down_votes"] == 0) & df["duration_ms"].between(2500, 10000)]
    df = df.sort_values(["up_votes", "duration_ms"], ascending=False).head(MAX_CANDIDATES)
    print(f"[ja] 女性候選 {len(df)} 段，讀取音檔...")
    want = set(df["path"])
    audio = {}
    with tarfile.open(dl(JA["tar"])) as tar:
        for m in tar:
            name = Path(m.name).name
            if name in want:
                audio[name] = tar.extractfile(m).read()
    rows = []
    for r in df.itertuples():
        if r.path in audio:
            rows.append({"path": r.path, "sentence": r.sentence, "client_id": r.client_id,
                         "gender": r.gender, "bytes": audio[r.path]})
    return rows


def load_tw() -> list[dict]:
    p = hf_hub_download(TW["repo"], TW["parquet"], repo_type="dataset", revision=TW["revision"])
    df = pd.read_parquet(p)
    df = df[df["gender"].map(is_female) & (df["down_votes"] == 0) & df["duration_ms"].between(2500, 10000)]
    # 優先選擇自填口音含「臺灣／台灣」者
    df["tw_accent"] = df["accents"].fillna("").str.contains("臺灣|台灣|Taiwan", regex=True)
    df = df.sort_values(["tw_accent", "up_votes", "duration_ms"], ascending=False).head(MAX_CANDIDATES)
    print(f"[tw] 女性候選 {len(df)} 段（自填台灣口音 {int(df['tw_accent'].sum())} 段）")
    return [{"path": r["path"], "sentence": r["sentence"], "client_id": r["client_id"],
             "gender": r["gender"], "accents": r["accents"], "bytes": r["audio"]["bytes"]}
            for _, r in df.iterrows()]


def process(lang: str, rows: list[dict], joiner: str, log: dict) -> dict | None:
    good = []
    for r in rows:
        try:
            a = analyze(decode(r["bytes"]))
        except subprocess.CalledProcessError:
            continue
        entry = {k: r[k] for k in ("path", "sentence") if k in r}
        entry.update({k: round(a[k], 2) for k in ("duration", "f0", "dr_db", "clip") if k in a})
        entry["selected_pool"] = score_ok(a)
        log.setdefault(lang, []).append(entry)
        if score_ok(a):
            good.append({**r, **a})
    print(f"[{lang}] 通過門檻 {len(good)} 段")
    built = build_sample(good, joiner)
    if built is None:
        return None
    y, text, used = built
    y = y / max(1e-6, np.max(np.abs(y))) * 0.9  # 峰值正規化到 -0.9 dBFS 左右
    sf.write(REF_DIR / f"{lang}_sample.wav", y, SR, subtype="PCM_16")
    (REF_DIR / f"{lang}_sample.txt").write_text(text + "\n", encoding="utf-8")
    return {
        "duration": round(len(y) / SR, 2),
        "density": round(density(used), 2),
        "text": text,
        # 不記錄錄音者自填的口音／出生地等資訊：SOURCES.md 會進公開倉庫
        "clips": [{"path": c["path"], "f0": round(c["f0"], 1), "dr_db": round(c["dr_db"], 1)} for c in used],
    }


def fetch_examples() -> list[dict]:
    import urllib.request

    out_dir = REF_DIR / "examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for name, url, desc in EXAMPLES:
        dst = out_dir / name
        if not dst.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "tts-prepare/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                dst.write_bytes(r.read())
        a = analyze(decode(dst.read_bytes()))
        results.append({"file": f"examples/{name}", "desc": desc, "url": url,
                        "duration": round(a["duration"], 2), "f0": round(a.get("f0", 0), 1),
                        "female_by_f0": a.get("f0", 0) >= F0_FEMALE_MIN})
        print(f"[examples] {name}：{a['duration']:.1f} 秒、F0 {a.get('f0', 0):.0f} Hz")
    (out_dir / "breezyvoice_example.txt").write_text(BREEZY_EXAMPLE_TEXT + "\n", encoding="utf-8")
    return results


def write_sources(ja: dict | None, tw: dict | None, examples: list[dict]) -> None:
    lines = [
        "# 參考音來源",
        "",
        "> 由 `scripts/prepare_ref_audio.py` 產生。音檔不進 Git，只有本檔與逐字稿的來源紀錄會進版控。",
        "> 女聲判斷依據：資料集自填性別為 female，且基頻中位數 ≥ 165 Hz（自動估計，非人工試聽）。",
        "> 挑選依據：長度 5–10 秒，語速密度（字／秒）優先，雜訊程度（動態範圍）次之；可合併同一說話者的兩段。",
        "> Common Voice 為 CC0；依其使用條款，不得嘗試辨識錄音者身分。本專案僅供個人非商業使用。",
        "",
        "## 正式參考音",
        "",
    ]
    for lang, info, src in (("ja", ja, JA), ("tw", tw, TW)):
        lines.append(f"### `{lang}_sample.wav`")
        if info is None:
            lines += ["", "未產生：找不到符合門檻的片段。", ""]
            continue
        lines += [
            "",
            f"- 資料集：`{src['repo']}`（revision `{src['revision'][:12]}`，CC0-1.0）",
            f"- 長度：{info['duration']} 秒，{SR} Hz 單聲道；語速密度 {info['density']} 字／秒",
            f"- 逐字稿：{info['text']}",
            "- 原始片段：",
        ]
        for c in info["clips"]:
            lines.append(f"  - `{c['path']}`（F0 {c['f0']} Hz，動態範圍 {c['dr_db']} dB）")
        lines.append("")
    lines += ["## 上游範例音（只用於流程測試）", ""]
    for e in examples:
        sex = "女聲（F0 估計）" if e["female_by_f0"] else "非女聲或無法判斷（F0 估計）"
        lines.append(f"- `{e['file']}`：{e['desc']}，{e['duration']} 秒，F0 {e['f0']} Hz，{sex}。來源：{e['url']}")
    (REF_DIR / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    REF_DIR.mkdir(exist_ok=True)
    log: dict = {}
    examples = fetch_examples()
    ja = process("ja", load_ja(), "", log)
    tw = process("tw", load_tw(), "，", log)
    write_sources(ja, tw, examples)
    (ROOT / "logs").mkdir(exist_ok=True)
    (ROOT / "logs" / "ref_audio_candidates.json").write_text(
        json.dumps({"ja": ja, "tw": tw, "examples": examples, "candidates": log}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for lang, info in (("ja", ja), ("tw", tw)):
        print(f"[{lang}] " + (f"✅ {info['duration']} 秒：{info['text']}" if info else "❌ 未產生"))


if __name__ == "__main__":
    main()
