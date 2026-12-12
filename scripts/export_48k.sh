#!/bin/bash
# 將 output/ 下的 wav 轉成 48 kHz / 16-bit 單聲道，輸出到 output/48k/（原檔保留不動）
# 用法：bash scripts/export_48k.sh [檔案...]   未指定檔案時轉換 output/*.wav
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p output/48k

files=("$@")
if [ ${#files[@]} -eq 0 ]; then
  shopt -s nullglob
  files=(output/*.wav)
fi
if [ ${#files[@]} -eq 0 ]; then
  echo "output/ 內沒有 wav 檔"
  exit 1
fi

for f in "${files[@]}"; do
  dst="output/48k/$(basename "$f")"
  ffmpeg -v error -y -i "$f" -ar 48000 -ac 1 -sample_fmt s16 "$dst"
  echo "✅ $dst"
done
