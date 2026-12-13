#!/bin/bash
# 從 tunnel 容器日誌找出 Cloudflare 臨時網址（每次容器重啟都會改變）
# 直接讀容器日誌：tunnel 依賴 ja profile 的 indextts-api，單獨指定 --profile tunnel 時 compose 會報錯
set -euo pipefail
url=$(docker logs tts-tunnel 2>&1 | grep -oE "https://[a-z0-9-]+\.trycloudflare\.com" | tail -1 || true)
if [ -z "$url" ]; then
  echo "找不到臨時網址：請先執行 docker compose --profile ja --profile tunnel up -d，等幾秒後再試" >&2
  exit 1
fi
echo "$url"
