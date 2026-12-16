#!/usr/bin/env bash
# Local build, explicit signing and verification only. No installation or upload.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -E -s -B "$SCRIPT_DIR/release_artifacts.py" "$@"
