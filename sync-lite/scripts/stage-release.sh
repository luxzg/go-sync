#!/usr/bin/env bash
# Download and verify a release into a new private directory for operator use.
set -euo pipefail

if [[ $# -eq 0 ]]; then
  echo 'Usage: bash stage-release.sh vMAJOR.MINOR[.PATCH][-alpha.N]'
  echo 'Downloads the static build for this Linux host into a new local directory.'
  exit 0
fi

if [[ $# -ne 1 || ! "$1" =~ ^v[0-9]+\.[0-9]+(\.[0-9]+)?(-alpha\.(0|[1-9][0-9]*))?$ ]]; then
  echo 'Specify one release tag, such as v0.5 or v0.6-alpha.1.' >&2
  exit 2
fi
if [[ $EUID -eq 0 || $(uname -s) != Linux ]]; then
  echo 'Run as an ordinary user on the target Linux host.' >&2
  exit 2
fi

case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  i?86) arch=386 ;;
  aarch64|arm64) arch=arm64 ;;
  armv7l) arch=arm ;;
  loongarch64) arch=loong64 ;;
  ppc64le|riscv64|s390x) arch="$(uname -m)" ;;
  *) echo 'No static release archive for this architecture.' >&2; exit 2 ;;
esac

tag="$1"
package="sync-lite-${tag#v}-linux-$arch"
archive="$package.tar.gz"
base_url="https://github.com/luxzg/go-sync/releases/download/$tag"
stage="$(mktemp -d "./$package.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT

for asset in "$archive" SHA256SUMS.downloads; do
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error \
    --location --connect-timeout 15 --max-time 300 --output "$stage/$asset" "$base_url/$asset"
done

(
  cd -- "$stage"
  awk -v asset="$archive" '
    $2 == asset && NF == 2 && length($1) == 64 && $1 ~ /^[a-f0-9]+$/ {
      print $1 "  " asset
      matches++
    }
    END { if (matches != 1) exit 1 }
  ' SHA256SUMS.downloads > archive.sha256
  sha256sum --strict -c archive.sha256
  tar -xOzf "$archive" -- "$package/sync-lite" > sync-lite
  test -s sync-lite
  chmod 0755 sync-lite
  identity="$(./sync-lite --version)"
  [[ "$identity" == "sync-lite ${tag#v} (sqlite: modernc; linux/$arch; "*')' ]]
  printf '%s\n' "$identity"
)

trap - EXIT
printf 'Verified candidate: %s/sync-lite\n' "$stage"
echo 'Follow the README steps for systemd setup or a backup-first update.'
