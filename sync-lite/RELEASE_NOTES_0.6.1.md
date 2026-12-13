**Security and reliability update for sync-lite 0.6.** Existing Brave clients
keep their base URL, sync chain and approval status. Chain review is still
optional and off by default. No upstream Brave source files were changed.

### What changed

- Rebuilt with Go 1.27.5. Validate clear requests and authentication input
  before upstream dispatch, protect internal IDs and avoid returning storage
  errors or logging chain IDs on clear.
- Keep downloads moving across full pages and large items. Bound queued and
  buffered requests, prevent duplicate namespaces caused by key spelling,
  and correct expired updates and first-seen tombstone accounting.
- Reject stale admin decisions. Show capacity and hidden revocations, with
  an **All dates** filter. Existing policies gain a decision-generation
  column automatically when review is enabled.
- The refreshed operator helper verifies the service template on install,
  temporarily inhibits systemd starts during updates, and checks stopped
  backups before replacing the binary.

### Install or update

For Debian/Ubuntu x86-64, choose **sync-lite-0.6.1-linux-amd64.tar.gz**
(static modernc). Other architectures are experimental cross-builds.

**Refresh the operator helper first** using the [download and review steps](https://github.com/luxzg/go-sync/blob/v0.6.1/sync-lite/README.md#install-or-update-with-one-command).
The old helper is not upgraded by installing a new server binary. Pause
independent writers and automatic restarts. On standard installations run:

```bash
sudo /usr/local/sbin/sync-lite-admin update v0.6.1
```

For custom installations use the [manual backup-first guide](https://github.com/luxzg/go-sync/blob/v0.6.1/sync-lite/README.md#upgrade-to-061).
Keep your backup private and [check two devices](https://github.com/luxzg/go-sync/blob/v0.6.1/sync-lite/MANUAL_TESTING.md)
after updating. No historical token replay or automatic restore is performed.

[Full changelog](https://github.com/luxzg/go-sync/blob/v0.6.1/sync-lite/CHANGELOG.md) · [Validation scope](https://github.com/luxzg/go-sync/blob/v0.6.1/sync-lite/MAINTENANCE.md)
