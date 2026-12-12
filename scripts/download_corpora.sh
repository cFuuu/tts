#!/bin/bash
# 下載動漫風格日文女聲語料到 ref_audio/_corpora（不進 Git）
#   あみたろの声素材工房 ITA コーパス（ノーマル、るんるん）：https://amitaro.net/voice/corpus-list/ita/
#   つくよみちゃんコーパス Vol.1：https://tyc.rei-yumesaki.net/material/corpus/
# 授權條款與標註文字見 ref_audio/SOURCES.md；僅供個人非商業使用，不得再散布語料本身
# 用法：bash scripts/download_corpora.sh
set -u
cd "$(dirname "$0")/.."
D=ref_audio/_corpora
mkdir -p "$D"
UA='tts-local-personal/1.0'

get() {  # get 名稱 網址
  local name=$1 url=$2
  if [ -d "$D/$name" ] && [ -n "$(ls -A "$D/$name")" ]; then echo "已存在，略過：$name"; return; fi
  echo "下載 $name ..."
  curl -fL -A "$UA" --retry 3 -o "$D/$name.zip" "$url" || { echo "❌ 下載失敗：$name"; return; }
  mkdir -p "$D/$name"
  python3 -c "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); z.extractall(sys.argv[2]); print('解壓', len(z.namelist()), '個檔案')" \
    "$D/$name.zip" "$D/$name"
  rm -f "$D/$name.zip"
}

get amitaro_normal https://amitaro.net/download/corpus/ITAcorpus_amitaro_2.2.zip
get amitaro_runrun https://amitaro.net/download/corpus/ITAcorpus_amitaro_runrun.zip
get tsukuyomi https://tyc.rei-yumesaki.net/files/voice/tyc-corpus1.zip

for d in "$D"/*/; do
  echo "$d：wav $(find "$d" -iname '*.wav' | wc -l) 個，$(du -sh "$d" | cut -f1)"
done
