# Open Work

The A01-A15 audit fixes and local remediation follow-ups are complete; evidence
is tracked in [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md).
Updated 2026-12-23 after `0.7`. This file contains remaining work; completed
checks/helpers are archived in [FINISHED_TASKS.md](FINISHED_TASKS.md).
Follow [AGENTS.md](AGENTS.md) before starting. See the [release notes](RELEASE_NOTES_0.7.md).

After 0.7 the focus is maintenance, not new features. Aim for roughly monthly
reviews of upstream and dependencies, with rebuilds as needed for Go security
fixes or findings from our own reviews. Optional ideas below are not scheduled.
Priorities below are planning, not blanket implementation or deployment approval.
The accepted unrepaired historical-token decision is complete, not an unfinished
0.4 repair task. Any future cursor/replay work requires a separate proposal and
the gates in [LEGACY_TOKENS.md](LEGACY_TOKENS.md). Release packaging and
operator validation remain distinct.

## Next Release: Automatic Backup Cleanup

- After a CLI or web update verifies the new backup and successful restart,
  keep the newest 2-3 verified automatic backups. Keep each matching rollback
  binary with its backup and remove older sets together.
- Never prune after a failed or interrupted update. Skip manual, incomplete
  or unrecognized backups. Test these cases and verify that each retained
  backup still has its matching binary. Version 0.7 still requires manual cleanup.

## P1: Validation And Repeatability

- Collect field feedback on [stable 0.7](README.md#later-updates) and
  [two-device sync](MANUAL_TESTING.md). Distinguish the published stable
  build from the operator's successful alpha upgrades. Never use live
  state for agent tests.
- Extend disposable coverage to Ubuntu and a fresh install from public
  assets. The Debian VM tests use a private mirror and disposable signatures.
  A controlled interruption is not a power-loss or mixed-installation test.
- Extend the initial `0.5` tab/history check with the
  [two-device checklist](MANUAL_TESTING.md). Preserve the existing chain and
  check other categories, edits, deletion, and resumed sync after restart.
- Extend candidate field validation beyond the confirmed `0.3.1` bookmark/edit/group,
  open-tab, and history transfers, using the [two-device checklist](MANUAL_TESTING.md).
  Check remaining categories and measure automatic timing/retry behavior if
  needed. Synthetic upgrade tests passed; no production server was accessed or
  updated by the agent.
- Ask the MIPS reporter to build the optional backend and report actual sync,
  router model/CPU, OS/firmware versions, Go/Zig versions, exact command, and
  sanitized errors. [Original request](https://github.com/brave/go-sync/issues/393#issuecomment-6260138531).
  Keep MIPS/ARM support experimental until actual target validation is available.

## P2: Maintenance And Operations

- Refresh the [maintenance baseline](MAINTENANCE.md) monthly and after advisories.
  Check Go, both SQLite drivers and their embedded engines, inherited modules,
  govulncheck, ShellCheck, and build prerequisites. Both selected drivers now
  contain SQLite 3.54.1. Keep modernc's required libc pin. This is a review
  reminder, not an unattended upgrade schedule.
- Review `brave/go-sync` monthly and after relevant advisories. Compare commits
  since the fork's last incorporated upstream revision, not just release tags:
  the current incorporated revision is `76745a639255f81c5a4a3d5093d6a3f0fa53f50e`.
  Follow the [upstream-sync policy](AGENTS.md#syncing-the-fork-with-upstream):
  review first, merge official changes only with approval, adapt custom code
  inside `sync-lite/`, and validate before deployment. Record review date,
  revisions, findings, and any deferred changes. No unattended pulls or merges.
- Investigate the unverified report of excessive SQLite writes/SSD wear,
  described as a write after each query. Measure reads, commits, checkpoints,
  and filesystem I/O under a small synthetic workload before diagnosing or
  optimizing. Preserve durability and sync semantics; retain a regression test
  for any confirmed defect. Do not label this as a proven bug.
- Consider CI for repeatable release builds and validation. The 0.5 workflow
  builds locally and uses a separate GitHub publication step. Add config-check
  mode only if useful; avoid metrics or health endpoints by default.
- Profile whether the new bounded expiry probe needs an expiry index at larger
  retained volumes. Do not claim disk-wear or throughput improvement without IO
  measurements; the clear-data benchmark measures only its documented sample.
- If performance work is approved, also measure representative commit counts,
  fsync/checkpoint activity and download BLOB sizes/memory. The 500-entry response
  limit is not a byte budget. These are profiling questions from the audit, not
  confirmed current resource failures or approval to change protocol limits.

## P3: Optional Access Control And Coverage

- Preferences were only partly tested across desktop and Android. Same-platform
  coverage and exact client/version combinations remain unrecorded.
- If protocol coverage is extended, review forward parent references and unknown
  outer `SyncEntity` fields. Existing synthetic follow-ups cover parent-before-child
  mapping and unknown specifics, not those cases; no browser defect or approved
  behavior change is established by this coverage gap.

## Community Feedback Follow-Up

- Improve fork discoverability and consider a separate repository or upstream
  backend-selection contribution in a future structural pass. The root README
  still belongs to upstream; discuss the ownership/rule change before editing
  it. Keep the current source layout working until a replacement is validated.
  [Issue discussion](https://github.com/brave/go-sync/issues/393).
- Consider optional lightweight container packaging after the native workflow is
  stable. A contributor offered packaging and testing help in the issue.
  Containers must remain optional; no Docker requirement is introduced.
- Clarify what a requested "sync profile export/import" would mean before
  planning it. A server database backup and a browser profile/chain export have
  different data and security requirements; the server cannot implement browser
  features by itself. [Browser-integration discussion](https://github.com/luxzg/go-sync/discussions/1#discussioncomment-17490864).
- Keep reports from other Chromium browser projects separate from Brave support
  claims. Client protocol/auth integration and custom UI/preference sync need
  their own tests and belong primarily to those browser projects.
- Gather feedback on optional chain review before considering
  mTLS/client-certificate features, especially Android provisioning.
  Do not treat a hidden hostname or Host-header restriction as authentication.
  [Public-access discussion](https://github.com/luxzg/go-sync/discussions/1#discussioncomment-17495429).
