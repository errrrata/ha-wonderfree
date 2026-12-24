#!/usr/bin/env bash
# Run the tests in Home Assistant's own image. Usage: tests/run.sh [image]
set -euo pipefail
IMAGE="${1:-ghcr.io/home-assistant/home-assistant:stable}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
docker run --rm --memory 512m --cpus 1 -v "$REPO:/repo:ro" \
  -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python3 "$IMAGE" -u /repo/tests/test_integration.py
