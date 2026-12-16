# sync-lite 0.7-alpha.2

**One signed launcher, reusable across versions.** Download and verify
`first-install.sh` once. Give it the release tag; it fetches the right
installer, verifies the exact URL and file digest, and starts the wizard.
There is no manual key placement. The wizard preserves matching trust
and refuses conflicting keys.

## New or existing 0.5 / 0.6 / 0.6.1 servers

See the [six-line installation guide](https://github.com/luxzg/go-sync/blob/v0.7-alpha.2/sync-lite/README.md#signed-installer-preview).
Use a standard Debian/Ubuntu x86-64 systemd host and the static modernc
build. Back up before adoption. Keep the LAN admin port private.

## Already on 0.7-alpha.1?

Do **not** rerun first install. Select the testing channel with
`sudo /usr/local/sbin/sync-lite-admin channel testing`. Open **About &
Updates**, check, review and confirm, or use
`sudo /usr/local/sbin/sync-lite-admin update v0.7-alpha.2`. Sign back in
and verify the running version, backup and existing chain after restart.

This is a prerelease. No Brave protocol, approval or database schema changes
from alpha.1. [0.6.1](https://github.com/luxzg/go-sync/releases/tag/v0.6.1)
remains stable.
