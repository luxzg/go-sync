#!/bin/bash
# Signed bootstrap for sync-lite on Debian/Ubuntu amd64. No release-specific state.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
umask 077

number='(0|[1-9][0-9]{0,7})'
if [[ $# != 1 || ! $1 =~ ^v$number\.$number(\.$number)?(-alpha\.$number)?$ ]]; then
    echo 'Usage: bash first-install.sh vMAJOR.MINOR[.PATCH][-alpha.N]' >&2
    exit 2
fi
if (( EUID != 0 )); then
    echo 'Run the verified launcher as root.' >&2
    exit 1
fi

url="https://github.com/luxzg/go-sync/releases/download/$1/sync-lite-install-linux-amd64.pyz"
tmp=$(mktemp -d /tmp/sync-lite.XXXXXXXXXX)
trap 'rm -f -- "$tmp"/{release.pub,install.pyz,install.pyz.url.sig,record}; rmdir -- "$tmp"' EXIT
cat > "$tmp/release.pub" <<'PEM'
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAXSPKUyqvE2m5QnrR6+IHked50tmbhylTzhnSXhPPAQ0=
-----END PUBLIC KEY-----
PEM

# Also bound file writes on older curl versions without streaming size checks.
fetch=(curl -q -fsSL --proto '=https' --proto-redir '=https' --max-redirs 3 --connect-timeout 10)
(ulimit -f 65536; "${fetch[@]}" --max-time 300 --max-filesize 67108864 -o "$tmp/install.pyz" "$url")
(ulimit -f 1; "${fetch[@]}" --max-time 60 --max-filesize 64 -o "$tmp/install.pyz.url.sig" "$url.url.sig")
[[ $(stat -c %s "$tmp/install.pyz.url.sig") == 64 ]]
hash=$(sha256sum < "$tmp/install.pyz")
printf '%s\n%s\n' "$url" "${hash%% *}" > "$tmp/record"
openssl pkeyutl -verify -rawin -pubin -inkey "$tmp/release.pub" \
    -in "$tmp/record" -sigfile "$tmp/install.pyz.url.sig"
/usr/bin/python3 -I "$tmp/install.pyz" --release-tag "$1" --installer-key "$tmp/release.pub"
