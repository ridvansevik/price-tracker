#!/usr/bin/env sh
# macOS / Linux: sürekli takip (çökerse 30 sn sonra yeniden başlar)
cd "$(dirname "$0")" || exit 1
while true; do
  python3 tracker.py
  echo "Takip durdu, 30 sn sonra yeniden başlatılıyor... (Ctrl+C ile çık)"
  sleep 30
done
