#!/usr/bin/env bash
# Re-download the official dataset into data/twiggy_genie_v1 (the JSON files are also committed).
set -euo pipefail
URL="https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
DEST="$(cd "$(dirname "$0")/../.." && pwd)/data"
TMP="$(mktemp -d)"
curl -sSL -o "$TMP/ds.zip" "$URL"
unzip -q -o "$TMP/ds.zip" -d "$TMP"
mkdir -p "$DEST/twiggy_genie_v1"
cp "$TMP"/twiggy_genie_v1/{README.md,restaurants.json,dishes.json,intents.json} "$DEST/twiggy_genie_v1/"
rm -rf "$TMP"
echo "dataset written to $DEST/twiggy_genie_v1"
