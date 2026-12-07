# sync-lite 0.6-alpha.2: Match a chain to its Brave Sync Username

Historical notes: see [stable 0.6](RELEASE_NOTES_0.6.md) for current downloads.

The admin page now shows the first eight and last eight characters of the
Brave Sync Username instead of the SHA-256 fingerprint. Tap or click the
info control for instructions. The operator verified the Username is visible
on desktop and Android; server field testing starts with this alpha.

This is an opt-in testing release. **0.5 remains the stable release.** There
is no automatic upgrade and no final 0.6 release pending publication.
The 0.6 alphas ship Linux x86-64 binaries only: static modernc (preferred)
and optional CGO/mattn. Other architecture downloads remain on stable 0.5.
The default server still accepts authenticated Brave chains exactly as in
0.5, with no admin listener or review table created on a fresh database.

## Upgrade from 0.5 or alpha.1

Use the static Linux amd64 build on the supported Debian/Ubuntu systemd layout.
Keep both ports private throughout this test; do not forward either port.
Keep your existing SQLite database, Brave sync chain, certificates and unit.
The operator helper installed for 0.5 rejects prerelease tags. Refresh it
**once** from your ordinary administrator account, inspect it, and then use the
same backup-first update command as before. If you already installed the
alpha.1 helper, only the last command is needed. You can skip alpha.1 entirely.

```bash
curl -fLO https://raw.githubusercontent.com/luxzg/go-sync/v0.6-alpha.2/sync-lite/scripts/sync-lite-admin.py
less sync-lite-admin.py
sudo install -o root -g root -m 0755 sync-lite-admin.py /usr/local/sbin/sync-lite-admin
sudo /usr/local/sbin/sync-lite-admin update v0.6-alpha.2
```

Keep the printed private backup directory. Check the service is active and
`/usr/local/bin/sync-lite --version` reports `0.6-alpha.2`. First verify your
existing chain still syncs **with review off**. The refreshed helper accepts
successive explicit alpha tags in numeric order and, eventually, the final
stable tag; it still refuses downgrades.

## Enable review

1. Make sure sync is already using HTTPS. The admin server reuses the same
   certificate and key. Use a DNS name covered by that certificate which
   resolves to this server's private LAN IPv4 address on your admin device.
   The sync URL in Brave stays unchanged, including its original port.
2. Choose a unique random password of at least 20 characters. Generate its
   salted verification hash without putting the password in shell history:

```bash
systemd-ask-password 'New sync-lite admin password:' | /usr/local/bin/sync-lite --hash-admin-password
```

3. Add these settings to the **existing** `/etc/sync-lite/sync-lite.env`.
   Substitute your server's private address, certificate hostname, and the
   generated hash. Do not put sync codes, bearer tokens or the plaintext
   admin password in this file. Keep the environment file private.

```ini
CHAIN_REVIEW=1
CHAIN_ADMIN_ADDR=192.168.1.10:8296
CHAIN_ADMIN_HOST=go-sync-lite.your-domain.com
CHAIN_ADMIN_PASSWORD_HASH='paste-the-generated-hash-here'
```

4. Before restarting, temporarily prevent **all** clients from reaching the
   sync port (not the admin port), for example with your LAN firewall.
   Restart with `sudo systemctl restart sync-lite` and check
   `sudo systemctl status sync-lite --no-pager`. From the LAN open
   `https://go-sync-lite.your-domain.com:8296/`; use the username **admin**.
   Do not bypass certificate warnings. The admin listener requires a dedicated
   numeric port, a specific RFC 1918 IPv4 bind address and a private TCP peer.
   It does not trust forwarded IP headers. Do not proxy or port-forward it;
   NAT/proxies can make a remote connection appear local.

## Test your existing chain

- **Pending:** On the requesting device, open `brave://sync-internals/`
  and find **About → Identity → Username**, not Client ID. Ignore spaces and
  the `@brave.com` suffix. Privately tell the admin only the first eight and
  last eight hexadecimal characters. Allow the known device to reach the
  sync port and refresh the admin page after it contacts the server. Compare
  **both ends** of the displayed username; if unsure, do not approve.
  New enrollments are pending. Alpha.1 decisions are preserved. A row from
  alpha.1 without a label shows “Waiting for this chain to reconnect” until
  its next authenticated request. Missing or duplicate labels cannot be
  approved. Labels are not proof of an individual person's identity.
- **Approve:** Select the matching row and approve it. Both devices in the
  chain share that identity. Restore normal trusted-LAN access to the sync
  port so the other device can connect. On the next sync attempt, create a disposable
  bookmark on one and confirm it reaches the other; edit it and check the
  reverse direction. Never share your sync code or token for diagnosis.
- **Deny/revoke:** An independent test chain must remain unable to upload or
  download. If testing revocation, subsequent requests from the revoked chain
  should stop, without deleting synced data. Approve again to resume. Restart
  the service and confirm the decisions persist.
- **What to expect:** Pending, revoked and unavailable review storage produce
  a temporary HTTP 503 with a retry hint, not a held connection. Brave generates
  its chain locally and may display it even while the server refuses sync.
  Actual retry timing and UI behavior are field-test items. Do not reset the
  chain or toggle History to force a retry.

Only when review is enabled, the server adds a nullable label column to its
review table. The decision still uses the full internal digest, never the
short label. No full username, device address or browser details are added
to the review table or logs.
Pending requests expire after 24 hours; at most 128 can be pending and 1,024
rows are retained overall. At capacity new keys are refused, not approved.
Approval is not per device: possession of an approved chain's credentials is
sufficient. In-flight commands already admitted are not cancelled by revocation.

**Recovery:** With both ports still LAN-restricted, set `CHAIN_REVIEW=0` and
restart to return to the original open-to-authenticated-chains behavior. This
does not delete decisions or data. Stable 0.5 and earlier do **not** enforce approval;
never roll back on a public listener expecting denial to persist. A binary
rollback does not restore data. Keep the stopped-service backup, and do not
restore it over newer writes without a separate recovery decision.
