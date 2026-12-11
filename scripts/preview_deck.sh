#!/usr/bin/env bash
set -euo pipefail

# Headless slide screenshot helper for visual QA (auto-detects Firefox or Chromium).
# Usage: bash scripts/preview_deck.sh <deck.html> <out-dir> [slide-count]

DECK_HTML="${1:-}"
OUT_DIR="${2:-/tmp/vsc-preview}"
COUNT="${3:-3}"

if [[ -z "$DECK_HTML" || ! -f "$DECK_HTML" ]]; then
  echo "Usage: preview_deck.sh <deck.html> [out-dir] [slide-count]" >&2
  exit 2
fi

ABS_HTML="$(cd "$(dirname "$DECK_HTML")" && pwd)/$(basename "$DECK_HTML")"
mkdir -p "$OUT_DIR"

BROWSER=""
MODE=""
if [[ -x "/root/playwright-tool/firefox/firefox" ]]; then
  BROWSER="/root/playwright-tool/firefox/firefox"
  MODE="firefox"
elif command -v firefox >/dev/null 2>&1; then
  BROWSER="$(command -v firefox)"
  MODE="firefox"
elif command -v google-chrome >/dev/null 2>&1; then
  BROWSER="$(command -v google-chrome)"
  MODE="chrome"
elif command -v chromium >/dev/null 2>&1; then
  BROWSER="$(command -v chromium)"
  MODE="chrome"
else
  echo "SKIP: No headless browser (firefox/chrome/chromium) found on PATH or /root/playwright-tool/firefox/firefox." >&2
  exit 0
fi

for i in $(seq 1 "$COUNT"); do
  OUT_PNG="$OUT_DIR/slide-${i}.png"
  URL="file://${ABS_HTML}?slide=${i}&static=1"
  if [[ "$MODE" == "firefox" ]]; then
    "$BROWSER" --headless --screenshot "$OUT_PNG" --window-size=1280,720 "$URL" >/dev/null 2>&1 || true
  else
    "$BROWSER" --headless --disable-gpu --screenshot="$OUT_PNG" --window-size=1280,720 "$URL" >/dev/null 2>&1 || true
  fi
  if [[ -f "$OUT_PNG" ]]; then
    echo "✓ Rendered $OUT_PNG"
  fi
done
