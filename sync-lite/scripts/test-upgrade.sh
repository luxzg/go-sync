#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LITE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
REPO_DIR="$(cd -- "$LITE_DIR/.." && pwd)"
GO="${GO:-go}"
BASELINE="${SYNC_LITE_UPGRADE_BASELINE:-1c0d957}"

command -v "$GO" >/dev/null
command -v git >/dev/null
command -v gcc >/dev/null
git -C "$REPO_DIR" cat-file -e "$BASELINE^{commit}"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/sync-lite-upgrade.XXXXXXXX")"
trap 'rm -rf -- "$WORK_DIR"' EXIT
mkdir "$WORK_DIR/legacy"
# Archive an explicit source allowlist; never copy runtime databases or config.
git -C "$REPO_DIR" archive "$BASELINE" -- go.mod go.sum sync-lite/go.mod sync-lite/go.sum \
  ':(glob)auth/*.go' ':(glob)cache/*.go' ':(glob)command/*.go' ':(glob)datastore/*.go' \
  ':(glob)schema/protobuf/sync_pb/*.go' ':(glob)sync-lite/*.go' ':(exclude,glob)**/*_test.go' |
  tar -x -C "$WORK_DIR/legacy"
cp "$LITE_DIR/upgrade_compatibility_test.go" "$WORK_DIR/legacy/sync-lite/"
mkdir -p "$WORK_DIR/legacy/sync-lite/testdata"
cp "$LITE_DIR/testdata/v0.2.sql" "$WORK_DIR/legacy/sync-lite/testdata/"

export GOWORK=off
unset SYNC_LITE_UPGRADE_TEST_DIR SYNC_LITE_UPGRADE_STAGE SYNC_LITE_UPGRADE_LEAVE_WAL
(
  cd "$WORK_DIR/legacy/sync-lite"
  CGO_ENABLED=0 "$GO" test -c -o "$WORK_DIR/old.test" .
)
cd "$LITE_DIR"
CGO_ENABLED=0 "$GO" test -c -o "$WORK_DIR/modernc.test" .
CGO_ENABLED=1 "$GO" test -tags sqlite_cgo -c -o "$WORK_DIR/mattn.test" .

for target in modernc mattn cross-driver; do
for mode in clean wal; do
  fixture_dir="$WORK_DIR/$target-$mode"
  mkdir "$fixture_dir"
  printf 'sync-lite disposable upgrade fixture\n' >"$fixture_dir/.synthetic-upgrade-test"
  export SYNC_LITE_UPGRADE_TEST_DIR="$fixture_dir"
  export SYNC_LITE_UPGRADE_STAGE=seed
  if [[ "$mode" == wal ]]; then
    export SYNC_LITE_UPGRADE_LEAVE_WAL=1
  fi
  (
    cd "$WORK_DIR/legacy/sync-lite"
    "$WORK_DIR/old.test" -test.run '^TestUpgradeFixture$' -test.v
  )
  unset SYNC_LITE_UPGRADE_LEAVE_WAL
  if [[ "$mode" == wal && ! -s "$fixture_dir/fixture.db-wal" ]]; then
    echo "Expected committed $BASELINE WAL data for the recovery test" >&2
    exit 1
  fi
  backends=("$target")
  if [[ "$target" == cross-driver ]]; then
    backends=(modernc mattn)
  fi
  for backend in "${backends[@]}"; do
    SYNC_LITE_UPGRADE_STAGE="$backend" "$WORK_DIR/$backend.test" -test.run '^TestUpgradeFixture$' -test.v
  done
  SYNC_LITE_UPGRADE_STAGE=old-version "$WORK_DIR/old.test" -test.run '^TestUpgradeFixture$' -test.v
  echo "PASS: $BASELINE -> current $target -> $BASELINE ($mode database)"
done
done
