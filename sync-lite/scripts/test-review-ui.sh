#!/usr/bin/env bash
# Offline desktop/mobile checks of the real admin HTML, with synthetic records.
set -euo pipefail
if [[ $# -ne 0 ]]; then echo "Usage: ./scripts/test-review-ui.sh" >&2; exit 2; fi
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
export GOWORK=off GOTOOLCHAIN=local CGO_ENABLED=0 SYNC_LITE_TEST_REVIEW_UI=1
exec "$HOME/sdk/go1.27.4/bin/go" test -count=1 -run '^TestReviewHelpInBrowser$' .
