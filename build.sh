#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

ICON_PNG='assets/icon.png'
ICONSET_DIR='assets/icon.iconset'
ICON_ICNS='assets/icon.icns'

if [[ ! -f "$ICON_PNG" ]]; then
  echo "Missing $ICON_PNG — see assets/README.md" >&2
  exit 1
fi

rm -rf "$ICONSET_DIR"
rm -f "$ICON_ICNS"
mkdir -p "$ICONSET_DIR"

for size in 16 32 64 128 256 512 1024; do
  sips -z "$size" "$size" "$ICON_PNG" --out "$ICONSET_DIR/icon_${size}x${size}.png" >/dev/null
done

cp "$ICONSET_DIR/icon_32x32.png" "$ICONSET_DIR/icon_16x16@2x.png"
cp "$ICONSET_DIR/icon_64x64.png" "$ICONSET_DIR/icon_32x32@2x.png"
cp "$ICONSET_DIR/icon_256x256.png" "$ICONSET_DIR/icon_128x128@2x.png"
cp "$ICONSET_DIR/icon_512x512.png" "$ICONSET_DIR/icon_256x256@2x.png"
cp "$ICONSET_DIR/icon_1024x1024.png" "$ICONSET_DIR/icon_512x512@2x.png"

iconutil -c icns "$ICONSET_DIR" -o "$ICON_ICNS"

uv run pyinstaller \
  --windowed \
  --noconfirm \
  --icon="$ICON_ICNS" \
  --name 'Kakao Summarizer' \
  --add-data 'web:web' \
  --add-data 'prompt_template.txt:.' \
  app.py

echo 'Built: dist/Kakao Summarizer.app'
