# sync-lite 0.7-alpha.4

This prerelease tests the signed CLI update from alpha.3 on Debian/Ubuntu
x86-64. Only the application version changes. Stable remains 0.6.1.

On a managed alpha.3 server, keep your backups and avoid concurrent service
restarts. Check that the channel is `testing` and the offer is `0.7-alpha.4`:

```bash
sudo /usr/local/sbin/sync-lite-admin status
sudo /usr/local/sbin/sync-lite-admin check
```

Review the version and checksum before confirming. The updater briefly
stops sync, verifies a backup, installs the release and checks the restart.

```bash
sudo /usr/local/sbin/sync-lite-admin update v0.7-alpha.4
sudo /usr/local/sbin/sync-lite-admin status
```

Check for a successful job, a verified backup and matching installed and
running versions. If interrupted, inspect status before retrying. Verify
your existing approval and [two-way sync](https://github.com/luxzg/go-sync/blob/v0.7-alpha.4/sync-lite/MANUAL_TESTING.md).
Do not rerun first install. See the [preview guide](https://github.com/luxzg/go-sync/blob/v0.7-alpha.4/sync-lite/README.md#signed-installer-preview)
for channel selection, first installs and adoption.
