# sync-lite 0.6-alpha.3: Admin UI refresh

Historical notes: this version was promoted to [stable 0.6](RELEASE_NOTES_0.6.md).

Linux x86-64 prerelease. **0.5 remains the latest stable release.**
See the [changelog](https://github.com/luxzg/go-sync/blob/v0.6-alpha.3/sync-lite/CHANGELOG.md)
for the history from 0.5 through alpha.1, alpha.2, and alpha.3.

## What changed since alpha.2

- The LAN admin page has a new design, a login form, and a **Log out** button.
  Use the same `admin` username and password. Brave's sync URL and chain
  approval rules are unchanged.
- Pending requests are shown for 48 hours; a later authenticated retry can
  appear as a fresh pending request. Dated revocations default to the
  past week, with month and year options (30 and 365 days). The filter only
  hides rows; it does not restore access. Older revocations with no recorded
  date are listed separately.
- Approved chains show **Last seen** after their next authenticated request.
  This records contact with the server, not successful delivery of an item.

## Upgrade from 0.5 or an earlier alpha

If you already refreshed the updater for an alpha, run the usual backup-first
update directly:

```bash
sudo /usr/local/sbin/sync-lite-admin update v0.6-alpha.3
```

If your updater still rejects alpha tags, refresh it once from your regular
administrator account. Review the script before installing it:

```bash
curl -fLO https://raw.githubusercontent.com/luxzg/go-sync/v0.6-alpha.3/sync-lite/scripts/sync-lite-admin.py
less sync-lite-admin.py
sudo install -o root -g root -m 0755 sync-lite-admin.py /usr/local/sbin/sync-lite-admin
```

Then run the update command above. Keep the printed backup. No config edits,
chain reset, or reapproval are needed. Open the same LAN HTTPS admin address
and check that your approved row is still present. If review is off, it stays
off. For first-time setup only, see the
[LAN configuration guide](https://github.com/luxzg/go-sync/blob/v0.6-alpha.3/sync-lite/RELEASE_NOTES_0.6-alpha.2.md#enable-review);
alpha.3 shows a form rather than an HTTP Basic sign-in prompt.
