#!/usr/bin/env bash
# Fixed validation entry points; never accepts arbitrary commands or revisions.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."
if [[ $# -eq 0 ]]; then
  echo 'Usage: ./scripts/validate-remediation.sh {check|smoke|upgrades|supplemental|followups|build|security|format|benchmark-clear|A01..A15}'
  echo 'Uses installed Go 1.27.5; disposable synthetic state only, no deployment.'
  exit 0
fi
if [[ $# -ne 1 ]]; then
  echo 'Expected one validation mode' >&2
  exit 2
fi
export GO="$HOME/sdk/go1.27.5/bin/go"
export GOTOOLCHAIN=local
export GOVULNCHECK="$HOME/sdk/go-tools/go1.27.5/govulncheck"
PATH="$(dirname "$GO"):$PATH"
export PATH
if [[ ! -x "$GO" ]]; then
  echo 'Install Go 1.27.5 in ~/sdk/go1.27.5 or review this pinned helper.' >&2
  exit 1
fi
run_upgrades() {
  # Include 0.5, all three 0.6 alphas, both stable 0.6 builds and the prior 0.7 alphas.
  for baseline in 1c0d957 287bdec 07d147a da0c613 bdb9cf5 \
      9a4257bcf8d7ede85e061fcebb5e2ec9e8d5de88 ec26b20583cc6aae3c05e8786dc2405871cc9db4 \
      418212aef63e632f1ae355f264bf13f2cbb16fe7 5ee3b8eaf3c8970b99c48369c0d88b49a9c3d1c0 \
      748a90e801e34048e8ba4aa44d46f50c8edb3d36 615e79e4eca69e4069c26e604f0e2b269d5406df \
      ba59266afe8f9eb5cd17629236735e3742945b64 707bbb5b50f0247eb55c4b521fccc63ab7e7ab05 \
      c0a3c87653431da9a880e00603c639d73a99d4a0 f95e23e29a9fa87651f75df530ebec2a56e2ebbe; do
    SYNC_LITE_UPGRADE_BASELINE="$baseline" ./scripts/test-upgrade.sh
  done
}

case "$1" in
  followups)
    export GOWORK=off
    CGO_ENABLED=0 "$GO" test -count=1 -run '^TestRemediation' ./...
    CGO_ENABLED=1 "$GO" test -race -tags sqlite_cgo -count=1 -run '^TestRemediation' ./...
    ;;
  benchmark-clear)
    export GOWORK=off
    CGO_ENABLED=0 "$GO" test -run '^$' -bench '^BenchmarkAuditA10Clear$' -benchmem -benchtime=3x -count=1 .
    ;;
  format) exec "$(dirname "$GO")/gofmt" -w ./*.go testdata/session_reconciliation_test.go ;;
  A12)
    ./scripts/smoke-test.sh
    run_upgrades
    ./scripts/test-session-reconciliation.sh
    ;;
  A01|A02|A03|A04|A05|A06|A07|A08|A09|A10|A11|A13|A14|A15)
    export GOWORK=off
    CGO_ENABLED=0 "$GO" test -count=1 -run "^TestAudit$1" ./...
    CGO_ENABLED=1 "$GO" test -race -tags sqlite_cgo -count=1 -run "^TestAudit$1" ./...
    ;;
  check) exec ./scripts/check.sh ;;
  smoke) exec ./scripts/smoke-test.sh ;;
  supplemental) exec ./scripts/test-session-reconciliation.sh ;;
  build) exec ./scripts/build.sh ;;
  security) exec ./scripts/security-check.sh ;;
  upgrades) run_upgrades ;;
  *) echo 'Unknown validation mode; run without arguments for usage' >&2; exit 2 ;;
esac
