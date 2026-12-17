# sync-lite 0.7

**Signed installation and easier updates for Debian/Ubuntu x86-64.**
The setup wizard installs the static server, systemd service and local
update helper. No Go, Docker or separate database service required.

Fresh installs, upgrades from older versions and later CLI or web updates
all download signed files directly from the
[GitHub Releases page](https://github.com/luxzg/go-sync/releases).

## Install or upgrade

- **New server or standard 0.5, 0.6 or 0.6.1:** follow the
  [signed installer guide](https://github.com/luxzg/go-sync/blob/v0.7/sync-lite/README.md#signed-installer).
  When upgrading a running standard installation, the wizard stops sync
  and automatically creates and verifies a backup before replacing the
  server. We recommend a separate backup as an extra precaution. Your
  database, configuration, sync chain and approval decisions are preserved.
  Don't use the old standalone script for this transition.
- **Already on a managed 0.7 alpha:** skip setup. Both channels offer 0.7.
  Run `sudo /usr/local/sbin/sync-lite-admin update v0.7` or use **About &
  Updates** if web updates are enabled. Run
  `sudo /usr/local/sbin/sync-lite-admin channel stable` to stop receiving prereleases.
- **Unmanaged or other architectures:** see the
  [manual download table](https://github.com/luxzg/go-sync/blob/v0.7/sync-lite/README.md#download-a-release).
  Managed updates support only the static Linux amd64 package.

## Future updates

Run `sudo /usr/local/sbin/sync-lite-admin update` or choose **Check for
updates → Review update → Confirm update and restart** in the optional
LAN-only HTTPS admin page. Both paths verify the signed release, briefly
stop sync, verify a backup and check the restart. There are no scheduled
update checks or unattended installs.

[See the About & Updates page after a successful update to 0.7](https://github.com/luxzg/go-sync/blob/master/sync-lite/about-updates.png).
The screenshot shows the optional `testing` channel. The default is `stable`.

The admin page, web updates and chain approval are separate choices.
Existing approvals are preserved. No Brave changes or chain reset needed.
After restart, sign back in or run `sudo /usr/local/sbin/sync-lite-admin status`.
Check the result before retrying. No database is restored automatically.

[Update and recovery guide](https://github.com/luxzg/go-sync/blob/v0.7/sync-lite/README.md#later-updates) · [Two-device checks](https://github.com/luxzg/go-sync/blob/v0.7/sync-lite/MANUAL_TESTING.md) · [Changelog](https://github.com/luxzg/go-sync/blob/v0.7/sync-lite/CHANGELOG.md)
