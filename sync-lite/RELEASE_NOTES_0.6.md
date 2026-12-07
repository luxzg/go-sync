# sync-lite 0.6

Stable release of the operator-approved alpha.3, with no changes to sync or
approval behavior. See the [full changelog](https://github.com/luxzg/go-sync/blob/v0.6/sync-lite/CHANGELOG.md)
for the progression from 0.5 through the three alphas.

## What changed since 0.5

- Optional chain approval, **off by default**. When enabled, an authenticated
  Brave chain must be approved before it can sync. Both server URL aliases
  and existing chain credentials still work.
- Separate LAN-only HTTPS admin page with password sign-in and logout, a
  shortened Brave Sync Username to match requests, pending and revoked
  lists, and first-seen and last-seen timestamps for approved chains.
  See the [setup guide and screenshot](https://github.com/luxzg/go-sync/blob/v0.6/sync-lite/README.md#optional-chain-review).
- The full Linux download matrix is back. Recommended for Debian/Ubuntu
  x86-64: **`sync-lite-0.6-linux-amd64.tar.gz`**, static with modernc SQLite.
  The optional x86-64 CGO package uses mattn. Other architectures are experimental
  cross-builds, not hardware-tested. No prebuilt MIPS binary is included.

## Install or upgrade

Use the [download and install guide](https://github.com/luxzg/go-sync/blob/v0.6/sync-lite/README.md#download-a-release)
for a fresh setup. For an existing standard Debian/Ubuntu x86-64 setup with
the operator helper installed, run:

```bash
sudo /usr/local/sbin/sync-lite-admin update v0.6
```

You can update directly from 0.5 or any 0.6 alpha. The helper backs up the old
installation first. Keep your existing SQLite database, Brave sync chain,
configuration, certificates, and any approval decisions. No reapproval is
needed. See the [manual backup-first path](https://github.com/luxzg/go-sync/blob/v0.6/sync-lite/README.md#upgrade-to-06)
for custom layouts or recovery. A binary rollback to 0.5 does **not** enforce
approval even if its decisions are still stored.
