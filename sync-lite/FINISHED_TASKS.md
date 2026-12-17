# Completed And Deferred Work

This archive records scope and decisions from the project conversation. It does
not claim fresh code verification or replace the changelog timeline.

## Completed / Reported

- 2026-12-17: the operator upgraded alpha.3 to alpha.4 via CLI, confirmed
  backup and restart, refreshed the LAN page, signed back in and verified
  the existing approval plus two-way tabs and history. Stable 0.7 promotion
  was approved. [VM checks](MAINTENANCE.md) cover both update channels,
  guarded backup interruption and manual recovery with synthetic data.

- 2026-12-17: the operator confirmed the alpha.2 to alpha.3 web update,
  verified backup status, matching versions and re-login. The service was
  running and admin login worked after overnight suspend and resume.

- 2026-12-16: the operator reported direct 0.6.1 to 0.7-alpha.2 adoption,
  verified backup and restart, retained approval, a successful manual check
  on the testing channel and working tab sync. This did not yet exercise a
  web-triggered installation or all sync categories.

- 2026-12-16: replaced manual public-key placement and installer setup
  with the version-independent signed launcher for 0.7-alpha.2.
  [VM test results](MAINTENANCE.md) are separate from operator deployment.

- 2026-12-16: the operator reported upgrading from 0.6 to 0.6.1 with
  the backup-first helper. Desktop and Android showed each other's new
  tabs with the existing approval intact. No broader retest was reported.
  Implemented the first signed installer and manual LAN/CLI update path
  in 0.7-alpha.1; see [remaining checks](TODO.md).

- 2026-12-13: addressed the 0.6 review in sync-lite only. Command validation,
  chain identity and approval, bounded paging, storage lifecycle, diagnostics,
  operator safeguards and the patched toolchain are covered in the
  [maintenance record](MAINTENANCE.md) and [0.6.1 notes](RELEASE_NOTES_0.6.1.md).
  The operator previously reported deploying stable 0.6.

- On 2026-12-07 the operator accepted the alpha.3 admin UI and authorized
  promotion to stable 0.6 without behavior changes. Keep the redacted UI
  screenshot and release history in the public docs; no final-binary
  field deployment is implied.

- On 2026-12-07 the operator updated from stable 0.5 to alpha.2 using the
  backup-first helper, observed desktop and Android history syncing before
  review, approved the existing chain in the LAN UI, and confirmed history
  sync resumed. This does not claim separate field verification of every
  sync category or unrelated-chain/expiry behavior.

- On 2026-12-07 the operator confirmed the same **Identity → Username** on
  desktop and Android Brave. This verifies where to find the value, not that
  alpha.1 or alpha.2 was deployed. The next field test starts at alpha.2.

- Implemented the opt-in LAN-only chain review admin service and explicit
  alpha version handling for the updater and release helpers. On-server and
  real-browser acceptance remain open. No automatic enrollment, automatic
  deployment or final 0.6 publication is part of the alpha workflow.

- On 2026-12-05, the operator backed up and updated the live system from 0.3.1
  to 0.5 and confirmed the running process reported Go 1.27.4. The operator also
  observed tabs in history on mobile and desktop Brave; other categories were
  not checked. The standalone operator helper did nothing on same-version update
  and rejected install over an existing unit. A real update using the helper and
  a fresh install are still pending. Archive and backup ordering tests use
  synthetic fixtures.

- On 2026-12-05, prepared the first downloadable release, `0.5`. Merged the
  reviewed Brave revision `76745a6`, adopted Go 1.27.4 and SQLite 3.54.1 on both
  drivers, and added a Linux package matrix and checksum-verified staging
  helper. See [maintenance](MAINTENANCE.md) and [release notes](RELEASE_NOTES_0.5.md).

- On 2026-11-20, moved the pinned build and validation workflows to Go 1.26.11
  for the 0.4.1 security rebuild. Added the 0.4 source baseline to the synthetic
  upgrade matrix. See [MAINTENANCE.md](MAINTENANCE.md) for scope and evidence.

- On 2026-11-13, completed a documentation-only knowledge-preservation review
  against installed rulebook revision `2026-11-08.2`, existing project docs and
  accessible project conversation/continuation records. Added the architecture,
  document-authority and continuation guide; clarified helper/manual recipe
  boundaries, the reproducibility pin, artifact availability and remaining work.
  No source/configuration, version, runtime or validation result changed; no
  build, test, deployment, commit or push was part of this pass. Public examples
  and fixtures remain sanitized.

- On 2026-11-06, integrated the completed 0.4 remediation/follow-up branch into
  this fork's `master` by an explicitly approved fast-forward, preserving the
  per-finding history. Updated current clone/build instructions and added
  [0.4 release notes](RELEASE_NOTES_0.4.md). Historical records remain intact;
  no original upstream files changed in this integration pass.
- Added fixed local release artifact preparation/verification with both Linux
  amd64 backends, versioned binary/source archives, source/license notices,
  build/native-runtime information, checksums and exact-artifact synthetic
  smoke checks. Outputs stay ignored in `dist/`; GitHub release publication and
  CI are separate optional work. No deployed server or real data was accessed.
- Both fresh 0.4 artifact sets passed build/verify and exact-package HTTP/HTTPS,
  signal/restart/persistence checks on 2026-11-06. Seven packaging-safety
  regressions pass, including ignored/index-hidden source exclusion. All
  checksums verify. Preferred modernc is static; native mattn's report records
  `libc.so.6` and GLIBC requirements through 2.34. Final artifacts are rebuilt
  from the clean final documentation commit; the manifest carries its revision.
- The user accepted unrepaired historical tokens for 0.4 while authorizing the
  merge/artifacts. This does not authorize replay, chain reset or data changes.

- On 2026-11-06, completed the authorized local remediation follow-ups without
  changing production sources, dependencies, schema, configuration or version
  `0.4`. Added batch parent-ID/reopen checks, plain/opaque AI Chat lifecycle and
  unknown-field preservation, command-level soft-quota/legacy-boost tests, root
  counter offsets, History bucket rotation and legacy/future count versions.
  `scripts/validate-remediation.sh followups` runs these and the legacy-token
  characterization on both backends. Full validation results are recorded in
  [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md#local-remediation-follow-ups).
- Completed the [legacy-token strategy assessment](LEGACY_TOKENS.md). Preserve
  the scalar protocol and existing records for 0.4; no automatic historical
  replay or retimestamping. Synthetic tests retain the oversized-tie and old
  skipped-token limitations. A future compound cursor and opt-in replay need
  explicit approval, client evidence and separate rollback/data-safety design.

- On 2026-11-06, implemented the A01-A15 audit remediation series as candidate
  `0.4` on `audit-remediation-0.4`, with separate finding commits and pushes.
  See [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md) for exact roots, regressions,
  compatibility evidence, integration follow-ups, commits and limits. Custom
  changes remain entirely in sync-lite; upstream/dependencies were not changed.
  Real production/browser/MIPS validation is separate and remains in TODO.
- The candidate adds transactional ordered clocks, stored-identity/tag lifecycle
  checks, coordinated counting, bounded HTTP/cache behavior, semantic validation,
  atomic clear and drained shutdown, lazy explicit History TTL retirement,
  metadata-only clearing, private fresh files, device-admission compatibility and
  reliable private in-memory stores. Old tied cohorts are not replayed, and
  existing version-2 counter offsets are not automatically recounted.

- On 2026-10-19, the operator confirmed `0.3.1`/modernc over HTTPS between Debian
  desktop and Android: bookmark delivery, a remote bookmark rename, fresh groups,
  open tabs, and history worked in both directions. Some transfers took several
  minutes. Phone: Brave Nightly 1.100.5 / Chromium 156.0.8078.39, 64-bit APK on
  Android 16. Exact delays and desktop browser version were not recorded.
  These are user-reported device checks, not exhaustive protocol coverage.
- Version `0.3.1` on 2026-10-19 added optional, bounded, privacy-safe conflict
  reason/type logging and remote-edit/group protocol tests. Both driver suites,
  race/privacy/rate-limit checks, HTTP/HTTPS smoke checks, govulncheck, and actual
  `0.2`/`0.3` synthetic upgrade/rollback matrices passed. Schema and write acceptance
  are unchanged. Diagnostics are disabled by default; additional field coverage
  remains in TODO.
- On 2026-10-19, added a two-device manual validation guide covering uniquely
  marked items, both directions, remote edits, sync-internals diagnostics,
  category/platform differences, privacy, and non-destructive troubleshooting.
  Linked it from installation/upgrade/testing instructions. This is documentation;
  `0.3` home-server/browser results remain pending operator confirmation.
- Version `0.3` work on 2026-10-19 added optional mattn selection through the
  `sqlite_cgo` build tag while retaining modernc as the preferred default.
  Both configurations passed automated Linux x86-64 tests. MIPS compilation and
  router execution remain unverified; the issue reply requests community testing.
- Incorporated reviewed official upstream revision
  `71f27af460f4524a1d4dac4c35d8e7ef2a072c50` unchanged outside `sync-lite/`.
  Adapted the datastore signature and explicit high-device-limit environment
  loading inside lite. Updated direct SQLite/protobuf dependencies with the
  required matching modernc libc pin; Go 1.26+ is now required for source builds.
- Corrected the SQLite insert-conflict return contract so upstream emits
  `CONFLICT` rather than acknowledging an unpersisted duplicate or increasing
  its item count. Added focused storage and protocol regressions. Busy WAL
  checkpoint results are now reported rather than ignored.
- Added and ran check, upgrade, smoke, security, and build helpers. Tests cover
  both drivers, same-chain devices, fresh schema, roots, conflicts/deletion,
  persistence, legacy schema, WAL busy results, and escaped filenames.
  Real-process checks cover version output and HTTP/HTTPS startup/shutdown.
- The synthetic upgrade matrix passed from actual archived `0.2` code through
  both `0.3` drivers and back to `0.2`, including committed WAL recovery. The
  application schema is unchanged; no data migration or client reset is needed.
  README documents a stopped-service private backup and binary-only update.
- The October maintenance pass used Go 1.26.9 and found no vulnerabilities with
  govulncheck in either driver configuration. Remaining embedded-engine and
  inherited-dependency follow-up is in MAINTENANCE and TODO. No home-server
  deployment or real browser/MIPS testing was performed in this pass.
- Initial Go/SQLite implementation and first-run use were reported working in
  February 2026. Version `0.2` was designated the tested baseline on 2026-02-13.
- The user reported six integration tests passing with
  `GOWORK=off go test ./...`: unauthorized access, commit/GetUpdates, disabled
  chains, gzip, chain isolation, and same client-side ID across chains.
  This is user-run local automated evidence; the suite was not rerun on 2026-09-13.
- Debian/Ubuntu deployment with systemd, a prebuilt binary, port 8295, readable
  certificate copies, and Brave base URLs was tested by the user. Exact desktop
  and phone validation scope is retained in README.
- Expanded two-way sync testing included passwords (1000+ imported), bookmarks
  and folders, autofill, sessions, tabs, tab groups, history, and partial
  preferences. This was user-reported remote/device validation, not an exhaustive
  compatibility or cryptographic audit.
- On 2026-05-26 the user reported desktop/phone syncing still working well after
  a couple of months.
- On 2026-09-13 the user confirmed continued password, bookmark, tab, and tab-group
  sync between updated Debian Brave Flatpak and Android Brave Nightly APK clients.
  Extended downtime, service restarts, and server reboots/restarts were exercised:
  syncing resumes when the service and network connectivity return. This is
  user-reported field evidence, not a fresh agent-run regression suite.
- Documentation alignment with rulebook revision `2026-09-12.2` was completed
  on 2026-09-13, including local agent guidance, evidence limits, open work, and
  this archive. No implementation or runtime validation was part of that pass.
- On 2026-09-13 the user settled versioning: current `0.2`, next `0.3`, optional
  patch versions such as `0.3.1`, and integer minor increments (`0.9` to `0.10`).
  Documentation-only changes retain the binary version. Changelog entries are
  newest first with datetime/timezone; missing historical times stay unknown.
- On 2026-09-13 the user clarified that merging official `brave/go-sync` updates
  into `luxzg/go-sync` is allowed as separately approved maintenance, even when
  upstream files change. Our custom modifications remain inside `sync-lite/`.
  Conflicts needing custom edits outside the folder require discussion.
- Source setup now clones the public `luxzg/go-sync` fork, enters `sync-lite/`,
  and links directly from README deployment to the clone/build instructions.
- Brave issue [#48909](https://github.com/brave/brave-browser/issues/48909) is
  closed; the [client fix](https://github.com/brave/brave-core/pull/37237) merged
  on 2026-06-18. Both server endpoint aliases and the tested base-URL setup remain.

## Deferred / Out Of Scope By Decision

- The 2026-11-06 follow-up authorization covers local remediation tests,
  legacy-token assessment, validation and documentation only. It does not
  authorize implementing replay/cursors, optional features, packaging, upstream
  merges, dependency upgrades, deployment, production access or device actions.
  A future replay implementation is not required to close this assessment and
  is not advertised as working. Real-device and MIPS/ARM evidence remain in TODO.
  Later that day, separate approval authorized master integration and local
  release packaging, now completed above; the earlier scope was not a permanent
  ban on those steps. Deployment and optional feature work were not authorized.
- A dependency-minimization refactor was deferred by the user: keep upstream
  auth, command, cache, datastore, and protobuf package reuse for now.
- Docker, external DynamoDB/Redis services, metrics, and health-check endpoints
  are unnecessary for the intended small self-hosted deployment.
- Importing an existing DynamoDB store was unnecessary for the initial clean
  clients. This is not permission to discard today's SQLite data.
- Automated ACME management in sync-lite is not required; the user chose an
  external certificate-copy-and-restart workaround.
- Linux x86-64 was confirmed as the supported server target on 2026-09-13. ARM and
  MIPS hardware support were deferred because testing hardware was unavailable. A reporter's
  `GOARCH=mipsle GOMIPS=softfloat go build` failed with `modernc.org/sqlite`;
  they reported success after switching to `github.com/mattn/go-sqlite3` and using
  `zig cc -target mipsel-linux-musleabi -static`. Neither result was reproduced
  here. Pure-Go implementation does not establish support for every Go target.
  The October `0.3` pass later added mattn as an optional build without replacing
  the working default. Native hardware validation remains outstanding in TODO.
  The separate write-amplification concern also remains active because it can
  be investigated on the supported target.
