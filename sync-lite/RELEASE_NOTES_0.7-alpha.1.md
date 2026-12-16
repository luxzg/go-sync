# sync-lite 0.7-alpha.1

**Testing release for Debian/Ubuntu x86-64.** Keep using
[0.6.1](https://github.com/luxzg/go-sync/releases/tag/v0.6.1) for stable deployments.

- New **About & Updates** page. No scheduled checks. Review and confirm
  signed updates from the LAN, or use the CLI with the admin UI disabled.
- Enable the admin UI without requiring approval. Switch chain approval on
  or off in the UI. Existing approved chains keep their decisions.
- Signed first-install wizard and backup-first adoption for the standard
  static 0.5, 0.6 and 0.6.1 systemd layout. No Brave changes or resets.

## Try it

Follow the [signed installer guide](https://github.com/luxzg/go-sync/blob/v0.7-alpha.1/sync-lite/README.md#signed-installer-preview)
on a disposable host first. Verify the pinned public key and installer
signature **before** running it. Do not use the old update script for this
transition. Managed updates cover the static modernc package only; the
optional amd64 CGO archive is a separate manual build.

Select the testing channel to see subsequent alphas. After restart, check
the job result and [verify sync](https://github.com/luxzg/go-sync/blob/v0.7-alpha.1/sync-lite/MANUAL_TESTING.md).
Please report your OS, starting version, update method and outcome without
including keys, credentials, chain identifiers or database contents.
