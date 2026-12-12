import os
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import snapshot_download

load_dotenv()
hf_token = os.getenv("HF_TOKEN") or None


def main() -> None:
    ckpt_dir = Path("checkpoints/fish-speech-1.5")
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    print("[1/2] 下載 Fish Speech V1.5 模型權重（約 1.47 GB）...")
    snapshot_download(
        repo_id="fishaudio/fish-speech-1.5",
        local_dir=str(ckpt_dir),
        token=hf_token,
    )

    # 確認解碼器權重存在（API 啟動參數會直接引用此檔名）
    decoder = ckpt_dir / "firefly-gan-vq-fsq-8x1024-21hz-generator.pth"
    assert decoder.exists(), f"找不到解碼器權重：{decoder}"

    print("[2/2] 檢查參考音...")
    ref_wav = Path("ref_audio/sample_ja.wav")
    ref_txt = Path("ref_audio/sample_ja.txt")
    missing = [str(p) for p in (ref_wav, ref_txt) if not p.exists()]
    if missing:
        print(f"⚠️ 尚未準備參考音：{', '.join(missing)}（請參考手冊 5.2）")
    else:
        print("✅ 參考音已就緒")

    print("✅ 資產初始化完成")


if __name__ == "__main__":
    main()
