# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["huggingface-hub", "pandas", "pyarrow", "numpy", "librosa", "soundfile"]
# ///
"""挑選年輕女聲參考音候選，並下載上游範例音供流程測試。

用法：
    uv run scripts/prepare_ref_audio.py

來源：
    - Common Voice（CC0）：只取自填年齡 teens / twenties 的女性，日文與台灣華語
    - あみたろの声素材工房 ITA コーパス（ノーマル、るんるん）：動漫風格日文女聲
    - つくよみちゃんコーパス：動漫角色風格日文女聲
    動漫語料需先執行 scripts/download_corpora.sh 下載到 ref_audio/_corpora/

產出：
    ref_audio/candidates/<id>.wav / .txt   每位候選人一段 5–10 秒參考音
    ref_audio/ja_sample.wav、tw_sample.wav  預設參考音（從候選複製）
    ref_audio/examples/*.wav                上游範例音（只用於流程測試）
    ref_audio/SOURCES.md                    來源、授權、標註文字與挑選依據
    logs/ref_audio_candidates.json          評分明細

AI 無法試聽：女聲以「資料集自填性別／語料說明」加「基頻中位數 ≥ 165 Hz」確認；
年輕程度以自填年齡與基頻（略為加分）估計。最終聽感需使用者確認。
"""

import json
import shutil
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
CAND_DIR = REF_DIR / "candidates"
CORPORA = REF_DIR / "_corpora"
SR = 24000  # 參考音統一取樣率
F0_FEMALE_MIN = 165.0  # 基頻中位數門檻（Hz）
MIN_DR_DB = 25.0  # 動態範圍門檻：語音段與背景段能量差（dB）
TARGET = (5.0, 10.0)  # 目標長度（秒）
MAX_CANDIDATES = 150  # 每種語言最多評分的 Common Voice 片段數
MAX_CORPUS_FILES = 60  # 每套語料最多評分的檔案數
YOUNG_AGES = {"teens", "twenties"}
# 響度正規化目標：有聲段平均 dBFS。IndexTTS 輸出音量會跟著參考音走，
# 參考音太響（例如 -21 dBFS）會讓輸出超出範圍被削波；-27 dBFS 與上游範例音相近
TARGET_VOICED_DBFS = -27.0
PEAK_CEILING = 0.9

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
CV_LICENSE = "CC0-1.0；依 Common Voice 條款，不得嘗試辨識錄音者身分"

# 動漫風格日文語料（授權條款見 SOURCES.md）
CORPUS_SOURCES = {
    "ja_amitaro_runrun": {
        "dir": "amitaro_runrun",
        "desc": "あみたろの声素材工房 ITA コーパス「るんるん」（弾んだおしゃべり向け、明るい女の子ボイス）",
        "url": "https://amitaro.net/voice/corpus-list/ita/",
        "license": "あみたろの声素材工房 利用規約：音声合成モデルや AI の学習も可、クレジット表記必須、"
                   "声素材ファイル自体の再配布は禁止",
        "credit": "学習データ：あみたろの声素材工房（https://amitaro.net/）",
        "prefer": "runrun",
    },
    "ja_amitaro_normal": {
        "dir": "amitaro_normal",
        "desc": "あみたろの声素材工房 ITA コーパス「ノーマル」（読み上げ向け、明るい女の子ボイス）",
        "url": "https://amitaro.net/voice/corpus-list/ita/",
        "license": "あみたろの声素材工房 利用規約：音声合成モデルや AI の学習も可、クレジット表記必須、"
                   "声素材ファイル自体の再配布は禁止",
        "credit": "学習データ：あみたろの声素材工房（https://amitaro.net/）",
        "prefer": "",
    },
    "ja_tsukuyomi": {
        "dir": "tsukuyomi",
        "desc": "つくよみちゃんコーパス Vol.1（CV.夢前黎、14 歳前後のアニメキャラクター風ボイス）",
        "url": "https://tyc.rei-yumesaki.net/material/corpus/",
        "license": "つくよみちゃんコーパス 利用規約：外部に公開しない場合は制限なし；"
                   "公開時はクレジット表記必須、コーパス自体の再配布は原則禁止",
        "credit": "つくよみちゃんコーパス（CV.夢前黎） https://tyc.rei-yumesaki.net/material/corpus/",
        "prefer": "01 wav",  # 原始音量版（另有 +12dB 增幅版）；zip 為 Shift-JIS，其餘字元會是亂碼
    },
}
N_CV = {"ja": 1, "tw": 3}  # Common Voice 每種語言取幾位候選（不同說話者）
DEFAULT_JA = "ja_amitaro_normal"  # ja_sample.wav 預設採用的候選（不存在時退回 Common Voice）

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
    """以 ffmpeg 將任意格式（mp3、96 kHz wav 等）解碼為單聲道 float32。"""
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
    f0, voiced, _ = librosa.pyin(y, fmin=70, fmax=600, sr=SR, frame_length=2048)
    f0_med = float(np.nanmedian(f0[voiced])) if np.any(voiced) else 0.0
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0] + 1e-9
    dr_db = float(20 * np.log10(np.percentile(rms, 95) / np.percentile(rms, 10)))
    clip = float(np.mean(np.abs(y) > 0.99))
    return {"ok": True, "y": y, "duration": dur, "f0": f0_med, "dr_db": dr_db, "clip": clip}


def voiced_dbfs(y: np.ndarray) -> float:
    """有聲段平均音量（dBFS）：以 1024 點音框計算，排除低於 -40 dBFS 的靜音框。"""
    frames = y[: len(y) // 1024 * 1024].reshape(-1, 1024)
    db = 20 * np.log10(np.sqrt((frames**2).mean(axis=1)) + 1e-9)
    voiced = db[db > -40]
    return float(voiced.mean()) if len(voiced) else -99.0


def normalize_loudness(y: np.ndarray) -> np.ndarray:
    """將有聲段平均調到 TARGET_VOICED_DBFS，峰值不超過 PEAK_CEILING。"""
    gain = 10 ** ((TARGET_VOICED_DBFS - voiced_dbfs(y)) / 20)
    y = y * gain
    peak = float(np.max(np.abs(y)))
    if peak > PEAK_CEILING:
        y = y * (PEAK_CEILING / peak)
    return y


def score_ok(a: dict) -> bool:
    return a["ok"] and a["f0"] >= F0_FEMALE_MIN and a["dr_db"] >= MIN_DR_DB and a["clip"] < 0.001


def density(clips: list[dict]) -> float:
    """語速密度：每秒字數。停頓多、念得慢的片段給克隆的資訊較少（無逐字稿時為 0）。"""
    return sum(len(c["sentence"].strip()) for c in clips) / sum(c["duration"] for c in clips)


def option_score(clips: list[dict]) -> float:
    """語速密度為主、雜訊程度次之；年輕女聲音高通常較高，基頻略為加分（每 20 Hz +1）。"""
    f0 = float(np.mean([c["f0"] for c in clips]))
    return density(clips) * 10 + min(c["dr_db"] for c in clips) * 0.5 + (f0 - 200) * 0.05


def best_option(clips: list[dict]) -> list[dict] | None:
    """在「單一片段」與「同一說話者的兩段」中，挑長度 5–10 秒、分數最高者。"""
    lo, hi = TARGET
    options = [[c] for c in clips if lo <= c["duration"] <= hi]
    by_spk: dict[str, list[dict]] = {}
    for c in clips:
        by_spk.setdefault(c["client_id"], []).append(c)
    for spk_clips in by_spk.values():
        for i, a in enumerate(spk_clips):
            for b in spk_clips[i + 1:]:
                if lo <= a["duration"] + b["duration"] + 0.3 <= hi:
                    options.append([a, b])
    return max(options, key=option_score) if options else None


def render(option: list[dict], joiner: str) -> tuple[np.ndarray, str]:
    """把選定片段接成一段（中間 0.3 秒靜音），並組合逐字稿。"""
    if len(option) == 1:
        return option[0]["y"], option[0]["sentence"].strip()
    a, b = option
    gap = np.zeros(int(SR * 0.3), dtype=np.float32)
    first = a["sentence"].rstrip()
    # 第一句已有句尾標點時不再加連接符號，避免出現「？，」這類重複標點
    sep = "" if not first or first[-1] in "。．.！!？?、，,…" else joiner
    return np.concatenate([a["y"], gap, b["y"]]), first + sep + b["sentence"].strip()


def save_candidate(cid: str, option: list[dict], joiner: str, meta: dict) -> dict:
    y, text = render(option, joiner)
    y = normalize_loudness(y)
    CAND_DIR.mkdir(parents=True, exist_ok=True)
    sf.write(CAND_DIR / f"{cid}.wav", y, SR, subtype="PCM_16")
    if text:
        (CAND_DIR / f"{cid}.txt").write_text(text + "\n", encoding="utf-8")
    info = {
        "id": cid,
        "duration": round(len(y) / SR, 2),
        "f0": round(float(np.mean([c["f0"] for c in option])), 1),
        "voiced_dbfs": round(voiced_dbfs(y), 1),
        "text": text,
        # 不記錄錄音者自填的口音／出生地等資訊：SOURCES.md 會進公開倉庫
        "clips": [{"path": c["path"], "f0": round(c["f0"], 1), "dr_db": round(c["dr_db"], 1)} for c in option],
        **meta,
    }
    print(f"[{cid}] ✅ {info['duration']} 秒、F0 {info['f0']} Hz：{text or '（無逐字稿）'}")
    return info


def is_female(g) -> bool:
    return isinstance(g, str) and g.lower().startswith("female")


def is_young(a) -> bool:
    return isinstance(a, str) and a.lower() in YOUNG_AGES


def load_ja() -> list[dict]:
    def dl(f):
        return hf_hub_download(JA["repo"], f, repo_type="dataset", revision=JA["revision"])

    df = pd.read_csv(dl(JA["tsv"]), sep="\t", quoting=3, dtype=str)
    dur = pd.read_csv(dl(JA["durations"]), sep="\t", dtype=str)
    df = df.merge(dur.rename(columns={"clip": "path"}), on="path", how="left")
    df["duration_ms"] = pd.to_numeric(df["duration[ms]"], errors="coerce")
    df["up_votes"] = pd.to_numeric(df["up_votes"], errors="coerce").fillna(0)
    df["down_votes"] = pd.to_numeric(df["down_votes"], errors="coerce").fillna(0)
    df = df[df["gender"].map(is_female) & df["age"].map(is_young) & (df["down_votes"] == 0)
            & df["duration_ms"].between(2500, 10000)]
    df = df.sort_values(["up_votes", "duration_ms"], ascending=False).head(MAX_CANDIDATES)
    print(f"[ja] 年輕女性候選 {len(df)} 段（{df['client_id'].nunique()} 位說話者），讀取音檔...")
    want = set(df["path"])
    audio = {}
    with tarfile.open(dl(JA["tar"])) as tar:
        for m in tar:
            name = Path(m.name).name
            if name in want:
                audio[name] = tar.extractfile(m).read()
    return [{"path": r.path, "sentence": r.sentence, "client_id": r.client_id, "bytes": audio[r.path]}
            for r in df.itertuples() if r.path in audio]


def load_tw() -> list[dict]:
    p = hf_hub_download(TW["repo"], TW["parquet"], repo_type="dataset", revision=TW["revision"])
    df = pd.read_parquet(p)
    df = df[df["gender"].map(is_female) & df["age"].map(is_young) & (df["down_votes"] == 0)
            & df["duration_ms"].between(2500, 10000)]
    df = df.sort_values(["up_votes", "duration_ms"], ascending=False).head(MAX_CANDIDATES)
    print(f"[tw] 年輕女性候選 {len(df)} 段（{df['client_id'].nunique()} 位說話者）")
    return [{"path": r["path"], "sentence": r["sentence"], "client_id": r["client_id"],
             "bytes": r["audio"]["bytes"]} for _, r in df.iterrows()]


def analyze_rows(lang: str, rows: list[dict], log: dict) -> list[dict]:
    good = []
    for r in rows:
        try:
            a = analyze(decode(r["bytes"]))
        except subprocess.CalledProcessError:
            continue
        entry = {"path": r["path"], "sentence": r.get("sentence", "")}
        entry.update({k: round(a[k], 2) for k in ("duration", "f0", "dr_db", "clip") if k in a})
        entry["selected_pool"] = score_ok(a)
        log.setdefault(lang, []).append(entry)
        if score_ok(a):
            good.append({**r, **a})
    print(f"[{lang}] 通過門檻 {len(good)} 段")
    return good


def cv_candidates(lang: str, rows: list[dict], joiner: str, src: dict, log: dict) -> list[dict]:
    """每位說話者各挑最佳組合，再依分數取前 N_CV[lang] 位（確保是不同的人）。"""
    good = analyze_rows(f"cv_{lang}", rows, log)
    by_spk: dict[str, list[dict]] = {}
    for c in good:
        by_spk.setdefault(c["client_id"], []).append(c)
    ranked = sorted(
        (opt for opt in (best_option(cl) for cl in by_spk.values()) if opt),
        key=option_score, reverse=True,
    )
    meta = {"source": f"Common Voice（`{src['repo']}`，revision `{src['revision'][:12]}`）",
            "license": CV_LICENSE, "credit": "", "style": "一般人朗讀（自填年齡 teens／twenties）"}
    return [save_candidate(f"{lang}_cv_young_{i}", opt, joiner, meta)
            for i, opt in enumerate(ranked[: N_CV[lang]], 1)]


def corpus_candidates(log: dict) -> list[dict]:
    results = []
    for cid, src in CORPUS_SOURCES.items():
        d = CORPORA / src["dir"]
        wavs = sorted(p for p in d.rglob("*") if p.suffix.lower() == ".wav") if d.is_dir() else []
        if src["prefer"]:
            wavs = [p for p in wavs if src["prefer"] in str(p).lower()] or wavs
        # 同時含 48k / 44.1k 版本時只取 48k（44.1k 可能是上層或下層資料夾）
        wavs = [p for p in wavs if not any(part.startswith("44") for part in p.relative_to(d).parts)] or wavs
        if not wavs:
            print(f"[{cid}] ⚠️ 找不到語料（請先執行 scripts/download_corpora.sh）")
            continue
        # 只記錄檔名：部分語料的資料夾名稱為 Shift-JIS 亂碼
        rows = [{"path": p.name, "sentence": "", "client_id": cid, "bytes": p.read_bytes()}
                for p in wavs[:MAX_CORPUS_FILES]]
        good = analyze_rows(cid, rows, log)
        opt = best_option(good)
        if opt is None:
            print(f"[{cid}] ❌ 沒有符合門檻的片段")
            continue
        meta = {"source": f"{src['desc']}，{src['url']}", "license": src["license"],
                "credit": src["credit"], "style": "動漫風格"}
        results.append(save_candidate(cid, opt, "", meta))
    return results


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
    (out_dir / "breezyvoice_example.txt").write_text(BREEZY_EXAMPLE_TEXT + "\n", encoding="utf-8")
    return results


def set_default(lang: str, cid: str) -> None:
    """把選定候選複製成 ref_audio/{lang}_sample.wav（與 .txt）。"""
    shutil.copyfile(CAND_DIR / f"{cid}.wav", REF_DIR / f"{lang}_sample.wav")
    txt = CAND_DIR / f"{cid}.txt"
    dst = REF_DIR / f"{lang}_sample.txt"
    if txt.exists():
        shutil.copyfile(txt, dst)
    else:
        dst.write_text("（IndexTTS 不使用逐字稿；此參考音來自無逐字稿對應的語料片段）\n", encoding="utf-8")
    print(f"[default] {lang}_sample ← {cid}")


def write_sources(cands: list[dict], defaults: dict, examples: list[dict]) -> None:
    lines = [
        "# 參考音來源",
        "",
        "> 由 `scripts/prepare_ref_audio.py` 產生。音檔不進 Git，只有本檔與逐字稿進版控。",
        "> 女聲判斷：資料集自填性別／語料說明為女性，且基頻中位數 ≥ 165 Hz（自動估計，非人工試聽）。",
        "> 年輕程度：Common Voice 只取自填年齡 teens／twenties；評分時基頻略為加分。",
        "> 挑選依據：長度 5–10 秒，語速密度（字／秒）優先，雜訊程度（動態範圍）次之；可合併同一說話者的兩段。",
        f"> 響度：有聲段平均正規化到 {TARGET_VOICED_DBFS} dBFS（峰值上限 {PEAK_CEILING}），"
        "避免 IndexTTS 輸出因參考音過響而削波。",
        "> 本專案僅供個人非商業使用，不散布參考音與生成音檔。",
        "",
        "## 預設參考音",
        "",
    ]
    for lang, cid in defaults.items():
        lines.append(f"- `{lang}_sample.wav` ← `candidates/{cid}.wav`")
    lines += ["", "## 候選參考音", ""]
    for c in cands:
        lines += [
            f"### `candidates/{c['id']}.wav`",
            "",
            f"- 風格：{c['style']}",
            f"- 來源：{c['source']}",
            f"- 授權／條款：{c['license']}",
        ]
        if c["credit"]:
            lines.append(f"- 標註文字：{c['credit']}")
        lines += [
            f"- 長度 {c['duration']} 秒、{SR} Hz 單聲道；平均基頻 {c['f0']} Hz；有聲段平均 {c['voiced_dbfs']} dBFS",
            f"- 逐字稿：{c['text'] or '（無；IndexTTS 不需要）'}",
            "- 原始片段：",
        ]
        lines += [f"  - `{p['path']}`（F0 {p['f0']} Hz，動態範圍 {p['dr_db']} dB）" for p in c["clips"]]
        lines.append("")
    lines += ["## 上游範例音（只用於流程測試）", ""]
    for e in examples:
        sex = "女聲（F0 估計）" if e["female_by_f0"] else "非女聲或無法判斷（F0 估計）"
        lines.append(f"- `{e['file']}`：{e['desc']}，{e['duration']} 秒，F0 {e['f0']} Hz，{sex}。來源：{e['url']}")
    (REF_DIR / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    REF_DIR.mkdir(exist_ok=True)
    if CAND_DIR.exists():
        shutil.rmtree(CAND_DIR)  # 每次重新產生，避免殘留舊候選
    log: dict = {}
    examples = fetch_examples()
    cands = corpus_candidates(log)
    cands += cv_candidates("ja", load_ja(), "", JA, log)
    cands += cv_candidates("tw", load_tw(), "，", TW, log)

    ids = [c["id"] for c in cands]
    defaults = {}
    ja_default = DEFAULT_JA if DEFAULT_JA in ids else next((i for i in ids if i.startswith("ja_")), None)
    tw_default = next((i for i in ids if i.startswith("tw_")), None)
    for lang, cid in (("ja", ja_default), ("tw", tw_default)):
        if cid:
            set_default(lang, cid)
            defaults[lang] = cid
    write_sources(cands, defaults, examples)
    (ROOT / "logs").mkdir(exist_ok=True)
    (ROOT / "logs" / "ref_audio_candidates.json").write_text(
        json.dumps({"candidates": cands, "defaults": defaults, "examples": examples, "scores": log},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
