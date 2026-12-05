# sync-lite 0.5

The first downloadable sync-lite release brings Brave Sync to a small
self-hosted Linux server with SQLite, native HTTPS, and systemd examples.
The static build needs only the binary and your service configuration.

## What changed

- Built with Go 1.27.4 and synced the fork with Brave upstream revision
  `76745a6`, including sync-command maintenance and newer AWS SDK dependencies
  inherited from upstream.
- Updated both SQLite backends to SQLite 3.54.1. The default uses modernc
  v1.64.0 with its matching libc v1.80.1. The optional CGO build uses
  mattn/go-sqlite3 v1.14.53.
- Carries forward the 0.4 fixes for sync ordering, tag ownership, accounting,
  request limits, graceful shutdown, and expiry.

## Get started

Choose `sync-lite-0.5-linux-amd64.tar.gz` for Debian or Ubuntu x86-64.
Check the archive against `SHA256SUMS.downloads` before extracting it. The
optional `linux-amd64-cgo` archive lists its required system libraries in
`RUNTIME.txt`. Linux 386, ARMv7, ARM64, LoongArch64, POWER little-endian,
RISC-V 64-bit, and IBM Z archives are experimental cross-builds.
MIPS remains a source-build option with an external toolchain.

For installation, see the [README download and setup guide](https://github.com/luxzg/go-sync/blob/v0.5/sync-lite/README.md#download-a-release).
Existing users can follow the [backup-first upgrade guide](https://github.com/luxzg/go-sync/blob/v0.5/sync-lite/README.md#upgrade-to-05).
Keep your existing SQLite database, Brave sync chain, server URL, and service
configuration. The 0.4 schema stays in place. Historical token omissions
remain as described in [Legacy Progress Tokens](https://github.com/luxzg/go-sync/blob/v0.5/sync-lite/LEGACY_TOKENS.md).

## Validation

The Linux x86-64 release checks cover both SQLite backends: authentication,
new-client setup, multi-device commits and downloads, bookmark edits, saved
tab groups, both command paths, and synthetic database upgrade/rollback.
The exact packaged binaries also receive HTTP/HTTPS lifecycle smoke tests.
These are server-side checks; no live Brave browser chain was used. On your server, use the
[two-device checklist](https://github.com/luxzg/go-sync/blob/v0.5/sync-lite/MANUAL_TESTING.md)
to verify sync with your Brave clients.

The Go runtime, build identity, source revision, and licensing notices are
available in the packages and release manifest.
