# sync-lite 0.7-alpha.3

This prerelease tests updating a running alpha.2 server through GitHub
Releases. **Only the displayed application version changes.** No changes
to sync, SQLite, approvals, the installer or the update process.

On alpha.2 with web updates enabled and the testing channel selected:

1. Open **About & Updates**, then **Check for updates**.
2. Select **Review update**, verify the target is `0.7-alpha.3`, then
   **Confirm update and restart** once.
3. Sign back in after restart. Check the running and installed versions,
   the latest job result and the backup. Verify your existing approval
   and [two-way sync](https://github.com/luxzg/go-sync/blob/v0.7-alpha.3/sync-lite/MANUAL_TESTING.md).

Do not rerun first install on a managed server. For CLI updates or a new
installation, see the [preview guide](https://github.com/luxzg/go-sync/blob/v0.7-alpha.3/sync-lite/README.md#signed-installer-preview).
Stable remains 0.6.1.
