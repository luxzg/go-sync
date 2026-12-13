#!/usr/bin/env bash
# Maintainer-only, one pinned Linux/amd64 SDK and scanner. No system changes.
set -euo pipefail
version=go1.27.5
checksum=174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91
sdk="$HOME/sdk"
target="$sdk/$version"
tools="$sdk/go-tools/$version"
if [[ $# == 0 ]]; then
  echo "Usage: ./scripts/install-go-sdk.sh install"
  echo "Install checksum-verified $version and govulncheck v1.10.0 under ~/sdk (Linux amd64 only)."
  exit 0
fi
if [[ $# != 1 || $1 != install || $(uname -sm) != 'Linux x86_64' || $EUID == 0 ]]; then
  echo "Expected: ./scripts/install-go-sdk.sh install (as a normal Linux amd64 user)" >&2
  exit 2
fi
for path in "$target" "$tools"; do
  if [[ -e "$path" || -L "$path" ]]; then
    echo "Refusing to overwrite $path" >&2
    exit 1
  fi
done
umask 077
work="$(mktemp -d "$sdk/.sync-lite-sdk.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
archive="$version.linux-amd64.tar.gz"
cd "$work"
curl --disable --proto '=https' --proto-redir '=https' --fail --location --silent --show-error \
  --max-time 240 --max-filesize 104857600 -o "$archive" "https://go.dev/dl/$archive"
printf '%s  %s\n' "$checksum" "$archive" > SHA256SUMS
sha256sum --strict -c SHA256SUMS
tar --no-same-owner -xzf "$archive"
export GOTOOLCHAIN=local GOWORK=off GOENV=off GOBIN="$work/tools"
export GOSUMDB=sum.golang.org GOPROXY=https://proxy.golang.org
unset GOROOT GOFLAGS GONOSUMDB GOPRIVATE GONOPROXY GOOS GOARCH
export PATH="$work/go/bin:$PATH"
[[ "$(go version)" == "go version $version linux/amd64" ]]
timeout 300 go install golang.org/x/vuln/cmd/govulncheck@v1.10.0
test -x tools/govulncheck
mkdir -p "$sdk/go-tools"
mv -nT go "$target"
test ! -e go
mv -nT tools "$tools"
test ! -e tools
"$target/bin/go" version
"$target/bin/go" version -m "$tools/govulncheck"
