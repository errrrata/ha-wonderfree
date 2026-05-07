#!/usr/bin/env bash
# Deploy the Wonderfree integration to a local Home Assistant instance.
# Usage: ./deploy.sh [ha_config_dir]
# Default HA config dir: /data/homeassistant/homeassistant

set -e

DEST="${1:-/data/homeassistant/homeassistant}/custom_components/wonderfree"
SRC="$(dirname "$0")/custom_components/wonderfree"

echo "Deploying $SRC → $DEST"
rsync -av --delete --exclude='__pycache__' --exclude='*.pyc' "$SRC/" "$DEST/"
echo "Done. Restart Home Assistant (or reload the Wonderfree integration) to apply changes."
