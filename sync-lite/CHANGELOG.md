# Changelog

Newest entries first. Documentation-only entries do not change the binary version.
Historical entries retain their known dates; missing times/timezones are not
invented. February follow-up changes are grouped because individual timestamps
were not recorded.

## docs - 2026-12-23 15:50 CET (Europe/Zagreb)

- Plan [automatic backup cleanup](TODO.md#next-release-automatic-backup-cleanup)
  for the next release. Version 0.7 still keeps all backups and rollback binaries.

## docs - 2026-12-17 09:17 CET (Europe/Zagreb)

- Clarify that the signed installer creates and verifies a backup when
  upgrading from 0.5, 0.6 or 0.6.1. A separate copy is an extra precaution.
- Show [About & Updates](about-updates.png) after a successful update to 0.7
  and record the shift to maintenance after this release.

## docs - 2026-12-17 09:00 CET (Europe/Zagreb)

- Link the signed install and update source in the 0.7 release description.
  Add a maintainer-only notes correction command. No change to the tagged
  release, downloads or installed software.

## 0.7 - 2026-12-17 08:45 CET (Europe/Zagreb)

- Use the [signed installer](README.md#signed-installer) for new Debian/Ubuntu
  x86-64 servers or to adopt a standard static 0.5, 0.6 or 0.6.1 installation.
  Do not use the legacy single-file helper to make this transition.
- Already managed, including 0.7 alphas? [Update via CLI or About & Updates](README.md#later-updates).
  Both paths verify the release, back up before replacement and check the
  restart. Stable is the default channel. Checks are manual, never scheduled.
- Enable LAN administration and web updates separately. Chain approval is
  controlled in the UI and persisted in SQLite. Existing decisions are kept.
  Disabling the listener does not remove a saved approval requirement.
- Promote alpha.4 without sync, storage or updater behavior changes. Restore
  the full Linux download matrix; managed updates use static amd64 only.
  The operator confirmed CLI upgrade to alpha.4, retained approval, tabs
  and history in both directions. See [release notes](RELEASE_NOTES_0.7.md)
  and [validation](MAINTENANCE.md).

## 0.7-alpha.4 - 2026-12-17 08:24 CET (Europe/Zagreb)

- Bump only the application version for the [signed CLI upgrade test](RELEASE_NOTES_0.7-alpha.4.md).
  No sync, approval, storage, installer or updater behavior changes.
- Add alpha.3 to the database upgrade checks and use it as the VM baseline.
  Record the operator's successful web upgrade to alpha.3 and subsequent resume.

## 0.7-alpha.3 - 2026-12-16 20:57 CET (Europe/Zagreb)

- Version-only application update for testing the signed alpha.2 to alpha.3
  upgrade through About & Updates. No sync, approval, storage or updater changes.
- Point the release fixtures at the alpha.2 baseline. See the
  [prerelease notes](RELEASE_NOTES_0.7-alpha.3.md).

## docs - 2026-12-16 20:44 CET (Europe/Zagreb)

- Simplify the README to download the signed launcher in the current
  trusted directory. The launcher still manages its own temporary files.

## 0.7-alpha.2 - 2026-12-16 20:39 CET (Europe/Zagreb)

- Add a reusable signed `first-install.sh`. Pick one tag; the launcher
  verifies the exact GitHub URL and installer digest before running setup.
  The wizard enrolls trust after confirmation and preserves matching keys.
- Keep alpha.1 managed upgrades on the CLI or LAN UI. No runtime protocol,
  chain approval or SQLite schema changes. See the [installation guide](README.md#signed-installer-preview).
- Exercise direct first install and 0.6.1 adoption as well as both alpha.1
  update paths on disposable Debian guests. Pin the launcher checksum and
  verify the documented download command during public release checks.

## docs - 2026-12-16 20:22 CET (Europe/Zagreb)

- Shorten the one-time alpha.1 installer instructions while retaining key
  and signature checks. Published binaries and signatures are unchanged.

## 0.7-alpha.1 - 2026-12-16 20:11 CET (Europe/Zagreb)

- Separate optional LAN administration from chain approval. Preserve existing
  decisions and store the approval switch in SQLite. Add About and opt-in
  manual updates; no scheduled checks or Brave protocol changes.
- Add a signed Debian/Ubuntu x86-64 installer for new hosts and adoption of
  standard 0.5/0.6/0.6.1 installations. Web and CLI updates share a local
  worker, expiring plans, backup verification and restart checks.
- Add Ed25519 publication checks and disposable Debian VM coverage. See the
  [prerelease guide](README.md#signed-installer-preview) before upgrading.

## 0.6.1 - 2026-12-13 13:38 CET (Europe/Zagreb)

- Rebuild with Go 1.27.5 after standard-library advisories. See the
  [release notes](RELEASE_NOTES_0.6.1.md) for the operator helper refresh.
- Bound buffered sync requests and protobuf batch sizes. Page large downloads
  by stored bytes without adding new splits inside legacy timestamp ties.
  Keep the initial Nigori record available to new clients.
- Report review storage failures without including chain or request details.
- Check destructive command payloads, reserved IDs and key lengths before
  upstream dispatch. Keep internal errors and clear-operation IDs private.
- Preserve chain identity across key spelling changes, continue full multi-type
  pages, and correct expired updates and initial tombstone accounting.
- Reject stale admin decisions and show capacity and hidden revocations.
  Review-enabled databases gain a decision generation column on startup.
- Guard stopped backups, verify copied files and SQLite on a scratch copy,
  and pin the fresh-install service template in the operator helper.

## 0.6 - 2026-12-07 18:17 CET (Europe/Zagreb)

- Promote the approved alpha.3 unchanged apart from the binary version.
  Restore the full Linux release matrix from 0.5; only x86-64 is supported.
- Add the redacted admin screenshot and stable install, upgrade, and optional
  chain review instructions. See the [release notes](RELEASE_NOTES_0.6.md).

## 0.6-alpha.3 - 2026-12-07 18:02 CET (Europe/Zagreb)

- Refresh the admin page with form sign-in and logout, a dark layout, and
  the same LAN, TLS, password and chain-approval policy.
- Show pending requests for 48 hours, filter dated revocations by age without
  removing them, and show throttled last-seen timestamps for approved chains.
- Preserve existing decisions on upgrade. See the [release notes](RELEASE_NOTES_0.6-alpha.3.md).

## Release tooling - 2026-12-07 17:26 CET (Europe/Zagreb)

- Add a guarded way to retire superseded 0.6 prerelease downloads without
  deleting their source tags or changing the stable release. No binary change.
- Retire the alpha.1 release and its downloads after alpha.2 publication.
  The alpha.1 Git tag remains available for source history and upgrade tests.

## 0.6-alpha.2 - 2026-12-07 17:20 CET (Europe/Zagreb)

- Show the first and last eight characters of the Brave Sync Username in
  chain review. The info control explains where to find it on desktop and
  Android. The full digest remains the internal decision key.
- Preserve existing decisions; populate old rows' labels on their next
  authenticated request. Refuse approval if the label is missing or ambiguous.
- Alpha.1 was not operator-tested. Start LAN testing directly with
  [alpha.2](RELEASE_NOTES_0.6-alpha.2.md); 0.5 remains stable.

## 0.6-alpha.1 - 2026-12-07 17:00 CET (Europe/Zagreb)

- Add optional chain approval before any sync command and a separate, private
  HTTPS admin listener. Existing services keep their normal behavior by default.
- Drain both listeners on shutdown so in-flight admin decisions can finish
  and receive acknowledgement before SQLite closes.
- Add explicit alpha-tag support in staging, updates and GitHub release tooling.
  Limit 0.6 prerelease binaries to Linux x86-64 only.
  See the [alpha guide](RELEASE_NOTES_0.6-alpha.1.md) before updating from 0.5.
  No final 0.6 release or production browser test is implied.

## docs - 2026-12-05 18:21 CET (Europe/Zagreb)

- Link to the install/update helper at the start of both deployment procedures.
- Record the operator's limited `0.5` tab/history check and observed helper
  no-op and install refusal. A version-to-version helper update is still pending.

## docs - 2026-12-05 18:16 CET (Europe/Zagreb)

- Document the standalone install/update helper for existing `v0.5` assets.
  The published release files and Go binary version are unchanged.
- Record the operator-confirmed 0.5 startup and defer any self-update feature.

## 0.5 - 2026-12-05 17:32 CET (Europe/Zagreb)

- Build with Go 1.27.4 and use the matching shared govulncheck. Merge Brave
  upstream `76745a6` and refresh the inherited AWS module graph.
- Update modernc SQLite to v1.64.0 with libc v1.80.1 and mattn to v1.14.53.
  Both embed SQLite 3.54.1. Keep stable protobuf v1.36.12 and Go 1.26.0 as
  the module's source minimum.
- Prepare the first downloadable release with verified archives, an architecture
  matrix, a checksum-verifying staging helper, and backup-first update guidance.
- Add a maintainer helper for preflight, atomic branch/tag push, draft uploads,
  remote checksum verification, and explicit GitHub publication.

## 0.4.1 - 2026-11-20 08:49 CET (Europe/Zagreb)

- Build and validate with [Go 1.26.11](https://go.dev/doc/devel/release#go1.26)
  for upstream security fixes, including [CVE-2026-97054](https://pkg.go.dev/vuln/GO-2026-6859)
  in `net/http`. Release verification checks the pinned Go version.
- Preserve the Go 1.26.0 source minimum, module dependencies, 0.4 schema and
  sync behavior. Add the 0.4 baseline to synthetic upgrade coverage. A running
  server picks up the patched Go runtime after binary replacement and restart.
- Pass full checks, both SQLite race suites, synthetic clean/WAL upgrade checks
  from 0.2 through 0.4, and both govulncheck configurations.

## docs - 2026-11-13 12:35 CET (Europe/Zagreb)

- Update the existing development continuation section with the last implementation
  state and immediate plans: operator 0.4 upgrade/two-device validation, then MIPS
  feedback. Keep accepted limits and optional backlog separate. Version stays 0.4;
  no code, configuration, builds, tests, commits or pushes.

## docs - 2026-11-13 11:30 CET (Europe/Zagreb)

- Align contributor guidance with installed rulebook revision `2026-11-08.2`
  while preserving the fork boundary, tested deployment layout, explicit
  commit/push holds, data safety and intentional 0.4 toolchain pin.
- Add a compact architecture, document-authority and continuation guide so
  development does not depend on an old chat. Distinguish current instructions
  from historical candidate/evidence records, manual shell recipes from agent
  helper invocations, and committed source from ignored local release outputs.
- Retain the accepted historical-token limitation, operator/MIPS validation
  gaps and optional backlog; preserve audit profiling/coverage questions as
  proposals, not newly approved fixes. Clarify the later local-packaging approval.
- Documentation reading, history comparison, link/consistency and diff review
  only. Version remains 0.4; no source/configuration inspection or modification,
  builds, tests, installs, deployment, shared-skill changes, commits or pushes.

## docs - 2026-11-06 20:18 CET (Europe/Zagreb)

- Record successful 0.4 artifact preparation and exact-package verification:
  both Linux amd64 binaries, binary/source archives, notices, source/build/
  runtime reports and complete checksums. Both packaged binaries passed the
  isolated HTTP/HTTPS, restart, persistence and signal checks.
- The preferred modernc binary is static. The optional native CGO build needs
  `libc.so.6` with GLIBC symbols through 2.34; retain runtime reports rather than
  claiming support on untested targets. Seven packaging-helper regressions pass.
- Record clean committed-snapshot builds, including exclusion of ignored and
  index-hidden local source changes. Final artifacts are rebuilt after this
  evidence commit; their manifest identifies the exact final source revision.
  Version remains 0.4. No production deployment or browser/MIPS field pass.

## 0.4 - 2026-11-06 20:13 CET (Europe/Zagreb)

- Integrate the completed remediation and local follow-ups into this fork's
  `master` by approved fast-forward, preserving all finding commits. Update
  current clone/build guidance and add concise 0.4 release notes.
- Record the operator's acceptance of unrepaired historical tokens. Keep
  existing data, chain, config, default backend and API aliases; no runtime,
  schema, dependency or fresh upstream change in this integration pass.
- Add fixed local release-artifact build/verify/test tooling: both Linux amd64
  binaries, versioned binary/source archives, legal/source notices, build/native
  runtime reports and checksums. Package only committed source/sanitized inputs;
  run exact archived binaries through isolated HTTP/HTTPS/restart smoke checks.
- Post-restart full/race, historical upgrade/WAL/reopen, supplemental, smoke and
  vulnerability checks passed. Final artifact verification follows the clean
  preparation commit. No GitHub release upload, automatic deployment or real
  client/hardware validation is claimed.

## 0.4 (validation) - 2026-11-06 19:42 CET (Europe/Zagreb)

- Complete the local remediation follow-ups: nested batch parent-ID mapping,
  plain/opaque AI Chat lifecycle and unknown-field preservation, command-level
  quota boundaries/legacy boosts, root offsets, History bucket rotation and
  legacy/future count-version characterization.
- Add a fixed `followups` validation mode. Both focused backends, full checks/
  race suites, HTTP/HTTPS smoke, actual 0.2/0.3/0.3.1 clean/WAL upgrade and
  old-version reopen matrices, supplemental checks, govulncheck and default
  static build passed with Go 1.26.10.
- Finish the legacy-token strategy assessment with synthetic HTTP regressions
  for old ties and skipped updates. Preserve existing data/scalar protocol;
  historical recovery is not automatic or claimed. Document future cursor/replay
  acceptance gates and inherited soft-quota acknowledgements without storage.
- Update guidance and close only completed local tasks. No runtime, version,
  schema, dependencies, configuration, upstream merge or production changes;
  candidate stays 0.4. Real-device/hardware checks and optional backlog remain.

## docs - 2026-11-06 16:00 CET (Europe/Zagreb)

- Record final commit/push and artifact-validation status. Make clone instructions
  explicitly select the 0.4 candidate branch, which is not merged into master.
  Keep real-device/architecture validation and legacy-token limitations explicit.
  No runtime changes; candidate version remains 0.4.

## 0.4 Candidate - 2026-11-06 15:58 CET (Europe/Zagreb)

- Complete the A01-A15 remediation series and integration corrections on the
  separate working branch. Keep all custom changes inside sync-lite.
- A12 follow-up: exercise each archived/current version's actual datastore
  write/readback API, preserving exact pre-write snapshots. Make its helper mode
  run real smoke/upgrade/supplemental checks and verify module checksums.
- Final automated checks passed: both backend/race suites, formatting/ShellCheck/
  vet, module integrity, HTTP/HTTPS signals/restart, actual 0.2/0.3/0.3.1 clean/WAL
  upgrade and old-version read/write reopen, supplemental tests and govulncheck.
- Align upgrade/manual instructions, task status and maintenance evidence.
  Existing data/config/chain are retained; the clock table is additive. Normal
  explicit History TTL retirement, approximate quotas and unreplayed old token
  ties are documented. Real-browser/MIPS checks remain pending; no deployment,
  upstream merge, dependency upgrade or private-data access was performed.

## 0.4 (in development) - 2026-11-06 15:48 CET (Europe/Zagreb)

- A01 integration follow-up: preserve version 1 only during initial server-root
  insertion, not ordinary updates carrying a server tag. A repeated-time root
  update now advances both modification time and version and rejects stale bases.
  Both focused/full/race suites and archived upgrade matrices passed.

## 0.4 (in development) - 2026-11-06 15:46 CET (Europe/Zagreb)

- A05 integration follow-up: treat NULL legacy expiry as non-expiring when
  protecting a live tag owner during TTL cleanup. Add a regression with an
  expired tombstone sharing a live nullable-expiry directive's reservation.
  Both focused/full/race suites and historical upgrade matrices passed.

## 0.4 (in development) - 2026-11-06 15:44 CET (Europe/Zagreb)

- A09 integration follow-up: combine the upstream disable/clear storage calls
  into one transaction through the request adapter. Cancellation or a deletion
  failure cannot commit only the disabled marker and strand retained payloads.
  Return committed invalidation metadata from the following interface call.
  Cancellation/failure regressions, full/race and upgrade matrices passed.

## 0.4 (in development) - 2026-11-06 15:42 CET (Europe/Zagreb)

- A06 integration follow-up: limit serialization to command state. Upload/body
  validation and response socket writes stay outside the gate; disabled state
  is rechecked inside it. Slow-upload/slow-response regressions, both full/race
  suites and built-service smoke checks passed.

## 0.4 (in development) - 2026-11-06 15:39 CET (Europe/Zagreb)

- A15: retain one private physical connection for each `:memory:` store, avoiding
  pool-created empty databases while preserving isolation between stores. Disk
  pooling is unchanged. Both backends/races, smoke and upgrade checks passed.

## 0.4 (in development) - 2026-11-06 15:26 CET (Europe/Zagreb)

- A14: require POST for authenticated sync commands on both endpoint aliases;
  other methods return 405 with `Allow: POST` before reading or changing state.
  Unauthenticated reachability probes still return 401. Both backend/race and
  HTTP/HTTPS smoke checks passed.

## 0.4 (in development) - 2026-11-06 15:24 CET (Europe/Zagreb)

- A13: avoid upstream's repeated-first-page device-admission loop through a
  request-local live-device sample. Preserve the 50/100 thresholds, roots and
  ordinary paginated downloads. Tests cover admission after 501 tombstones on
  both backends; upstream source remains untouched.

## 0.4 (in development) - 2026-11-06 15:22 CET (Europe/Zagreb)

- A11: create fresh SQLite files with mode 0600; preserve permissions of existing
  files. Use a private first-install state directory and `UMask=0077` in both
  documented/sample service units. Existing installations retain operator-managed
  ownership and deliberate group access unless the operator changes them.
- Record shared maintainer SDK/UI-tool locations and deliberate compiler updates.

## 0.4 (in development) - 2026-11-06 15:19 CET (Europe/Zagreb)

- A10: clear data using only identity/type metadata, not encrypted payloads,
  inside one writer transaction. Preserve disabled markers, cache invalidation
  and other-chain data. A synthetic 100 x 64 KiB modernc sample reduced Go
  allocations from 13,264,741 to 87,506 B/op; full/race and upgrade checks passed.

## 0.4 (in development) - 2026-11-06 15:17 CET (Europe/Zagreb)

- A07: sweep expired cache hints on insertion and cap disposable hints at 1024,
  falling back to SQLite rather than evicting pending interim quota counters.
  Expiry, capacity, concurrency and complete protocol/race checks passed.

## 0.4 (in development) - 2026-11-06 15:16 CET (Europe/Zagreb)

- A05: retire explicitly expired History-family rows in bounded chain-scoped
  transactions, preserving normal tombstones, tag ownership and clock watermarks.
  Recommitting expired History becomes visible again. No expiry work means no
  cleanup write transaction; no bulk startup deletion or count recount is added.
- Historical tests now expect only the known expired History fixture to retire
  on a History read; startup and every other original value remain preserved.
  Both backend/race suites and all old-version upgrade matrices passed.

## 0.4 (in development) - 2026-11-06 15:11 CET (Europe/Zagreb)

- A09: track and drain handlers before SQLite cleanup, force-close timed-out
  connections, propagate request cancellation through the datastore adapter,
  and report failed shutdown instead of unconditional success. If handlers remain
  stuck, skip database cleanup and exit with failure for normal WAL recovery.
- Validate TLS files/settings before opening storage; clean up on listen failure.
  Both driver/race suites, forced/stuck/cancelled-request tests, real HTTP/HTTPS
  signal/restart smoke checks and all archived upgrade matrices passed.

## 0.4 (in development) - 2026-11-06 15:08 CET (Europe/Zagreb)

- A02: preserve client-tag reservation ownership on repeated deletion; validate
  and reacquire ownership on resurrection. Use stored tags even when omitted
  from updates. Account for confirmed resurrection with request-local deltas,
  preserving existing quota baselines and the upstream datastore interface.

## 0.4 (in development) - 2026-11-06 15:05 CET (Europe/Zagreb)

- A06: serialize complete authenticated commands with cancellable waiting so
  overlapping requests cannot lose shared interim deltas or overwrite counts
  from stale snapshots. Preserve existing quota offsets and both aliases.
  Both race suites and all prior-version upgrade matrices passed.

## 0.4 (in development) - 2026-11-06 15:03 CET (Europe/Zagreb)

- A01: allocate commit-ordered per-chain/type timestamps in the entity write
  transaction. Add durable `sync_clocks` state without rewriting existing rows.
  Preserve root versions and creation times. Cover frozen clocks, 499/500/501
  pages, late commits, independent handles, rollback and reopen on both drivers.
- Actual 0.2/0.3/0.3.1 clean/WAL upgrades and old-version reopen passed. Legacy
  snapshots still compare all original objects/rows exactly; the one new table
  has independent schema/behavior tests. Existing tied cohorts/tokens are not
  repaired automatically. Historical pagination fixtures now seed legacy raw
  timestamps explicitly rather than expecting new writes to remain unordered.

## 0.4 (in development) - 2026-11-06 14:59 CET (Europe/Zagreb)

- A08: validate optional envelope fields before reused handlers and route unsafe
  empty/unknown specifics or missing History tags to per-entry INVALID_MESSAGE.
  Valid entries in the same batch and typed encrypted data retain normal behavior.

## 0.4 (in development) - 2026-11-06 14:57 CET (Europe/Zagreb)

- A04: enforce independent 10 MiB wire/decoded request limits without accepting
  truncated protobuf prefixes. Reject corrupt gzip before dispatch. Bound HTTP
  header/body/write/idle lifetimes; add real slow-client and boundary regressions.

## 0.4 (in development) - 2026-11-06 14:55 CET (Europe/Zagreb)

- A03: validate updates against stored type and tag before applying the History
  version exception. Reject identity changes without modifying data; omitted
  tags retain stored identity. Both backend/race suites and archived upgrade
  matrices passed. Added stable focused-test and formatting helper modes.

## 0.4 (in development) - 2026-11-06 14:39 CET (Europe/Zagreb)

- A12: strengthen restart persistence checks (seed once), independently recover
  old committed WAL through each SQLite backend, and reject duplicate/missing
  identities in supplemental protocol assertions. Add a resumable audit tracker.
- This is an unreleased working-branch series, not an automatic server update.

## docs - 2026-10-19 22:32 CEST (Europe/Zagreb)

- Streamlined release, maintenance, and validation documentation around public
  features and supported workflows. Kept the optional diagnostic setting,
  privacy restrictions, backup guidance, and tested platform limits.
- Consolidated operator-reported two-way sync results and retained general
  accounting and client-tag lifecycle follow-up tasks.

Validation: reviewed Markdown links, documented commands, and the documentation
diff. No code, tests, dependencies, schema, or binary changes; version remains
`0.3.1`.

## docs - 2026-10-19 19:08 CEST (Europe/Zagreb)

- Recorded successful `0.3.1` field transfers: desktop bookmark to phone,
  phone-side rename back to desktop, and fresh groups in both directions.
  Exact delays were not measured.
  Recorded the reported Nightly/Chromium/Android versions separately from
  historical coverage, without personal device information.
- Updated remaining field-validation scope without implying complete coverage
  of all data types or platforms. No runtime change or build; service version
  remains `0.3.1`.

## 0.3.1 - 2026-10-19 18:39 CEST (Europe/Zagreb)

- Added opt-in `SYNC_LOG_CONFLICTS=1` diagnostics for missing-record,
  version-mismatch, duplicate-tag, and duplicate-ID conflicts. Logs contain only
  operation, reason, and numeric type, with a 30-second per-key rate limit and
  bounded memory. The default remains disabled; schema, data, authentication,
  write acceptance, and endpoint behavior are unchanged.
- Added synthetic protocol coverage for remote bookmark edits, opaque encrypted
  payloads, incremental polling, stale-version rejection/retry, and fresh saved
  groups/tabs from both devices. Extended the isolated upgrade helper with a
  reviewed source-baseline override for checking actual `0.3` as well as `0.2`.
- Added backup-first deployment and non-destructive diagnostic instructions.

Validation: both backend suites/race checks, diagnostic privacy/rejection and
rate-limit tests, HTTP/HTTPS lifecycle smoke checks, both govulncheck runs, and
clean/WAL upgrade/rollback matrices from actual `0.2` and `0.3` passed. All state
was synthetic. No production deployment or real-device test was performed.

## docs - 2026-10-19 18:06 CEST (Europe/Zagreb)

- Added MANUAL_TESTING with a two-device browser checklist: fresh uniquely
  named items, bookmark edits in the reverse direction, tabs/groups and optional
  categories, sync-internals views, delays, safe troubleshooting, and privacy.
  Linked it from README setup/upgrade/testing and the pending operator task.
  Diagnostic counters or Nigori keys alone are not treated as proof of arrival.
- Version remains `0.3`; no code, builds, deployment, or real-device tests were
  performed. Browser field validation remains pending operator results.

## docs - 2026-10-19 17:39 CEST (Europe/Zagreb)

- Recorded standing user authorization to commit and push completed authorized
  passes or coherent parts of a larger task unless explicitly held. If push
  fails, ask the user to push instead of forcing it. Separate approval rules
  for upstream merges, deployment, and production data remain unchanged.
  Service version remains `0.3`.

## 0.3 - 2026-10-19 17:25 CEST (Europe/Zagreb)

- Retained modernc as the preferred default and added optional
  `mattn/go-sqlite3` selection with the `sqlite_cgo` build tag. Both driver
  configurations passed Linux x86-64 tests. MIPS compilation/router operation
  remain untested; documented the experimental Zig command and requested
  hardware/OS/firmware feedback in a prepared issue reply.
- Integrated official Brave upstream master at
  `71f27af460f4524a1d4dac4c35d8e7ef2a072c50`, preserving fork history and leaving
  upstream files unchanged from that revision. Custom lite adaptations cover
  `GetUpdatesForType`'s `int` limit and explicit high-device-limit env loading.
  The update includes upstream auth fixes, command refactors, and AI Chat
  protobuf definitions; actual AI Chat browser sync is not claimed tested.
- Updated SQLite drivers to modernc `v1.60.1` and mattn `v1.14.52`, both embedding
  SQLite 3.53.4. Pinned modernc libc to the required `v1.77.1`, updated protobuf
  to `v1.36.12`, and reconciled inherited modules with upstream. Source builds
  now require Go 1.26+. Checked with the already installed Go 1.26.9 compiler.
- Kept the application schema, sync-chain identities, endpoint aliases, runtime
  config, and service layout. Added `--version`, escaped SQLite filename URIs,
  and driver-specific per-connection WAL/5000 ms busy-timeout options. Both
  backends explicitly use synchronous=FULL to preserve default durability;
  the `:memory:` development special case remains supported.
- Fixed a pre-existing insert-conflict contract bug: duplicate ID/tag inserts
  now return the error required by upstream to report `CONFLICT`, preventing
  false successful acknowledgments and count increments. Busy WAL checkpoint
  results now produce explicit errors.
- Added driver-neutral storage/protocol regression tests and a synthetic `0.2`
  fixture. Added helpers for formatting/ShellCheck/vet/tests, upgrade checks,
  real-process HTTP/HTTPS smoke tests, govulncheck, and static deployment builds
  with checksums and version/build metadata.
- Verified actual archived `0.2` -> `0.3` modernc -> `0.3` mattn -> `0.2`
  read/write/reopen compatibility, exact BLOB/metadata/schema preservation, and
  committed-WAL recovery on disposable databases. No schema migration or client
  reset is needed. Documented a private stopped-service backup and binary-only
  upgrade, retaining explicit operator control of any restore.
- Recorded dated maintenance results and remaining work in MAINTENANCE/TODO.
  Both govulncheck configurations found no vulnerabilities. SQLite 3.54.1 is
  newer than the drivers' bundled engine; its 32-bit fix needs review before
  promoting experimental MIPS builds. Inherited unused/deprecated modules and
  community distribution/access-control suggestions remain follow-up work.

Validation: default no-CGO tests, both race-enabled driver suites, vet,
ShellCheck, the cross-version upgrade matrix, actual HTTP/HTTPS aliases and
SIGINT/SIGTERM/restart/TLS validation, and both govulncheck runs passed. All data
and certificates were synthetic. No production service or real browser/router
was used; the existing `0.2` field evidence remains separately recorded.

## docs - 2026-09-13 19:13 CEST (Europe/Zagreb)

- Kept the tested release at `0.2`. Recorded the agreed next code version `0.3`,
  optional patch versions such as `0.3.1`, and integer minor increments (`0.9`
  to `0.10`). Removed obsolete numbering uncertainty and arranged this changelog
  as a newest-first timeline while preserving historical facts.
- Clarified upstream maintenance: merge official `brave/go-sync` changes into
  `luxzg/go-sync` after review and approval; our custom edits stay in `sync-lite/`.
  Added monthly review of upstream commits as well as releases. Custom conflict
  resolutions outside the folder require discussion; no unattended updates.
- Corrected development setup to clone the fork and build inside `sync-lite/`.
  Linked README deployment directly to the clone/run/test/build chapter, kept
  the tested binary/systemd layout and port `8295`, consolidated duplicate setup
  instructions, and replaced hostnames with generic examples. Retained the
  initial development workflow as historical prose rather than an active recipe.
- Recorded the user's September 13 field report: updated Debian Brave Flatpak
  and Android Brave Nightly APK clients still synchronize passwords, bookmarks,
  tabs, and tab groups. Sync resumes after extended downtime, service restarts,
  and server reboots when the service becomes reachable again.
- Updated the [Brave URL-path issue](https://github.com/brave/brave-browser/issues/48909)
  to closed, referencing the [merged client fix](https://github.com/brave/brave-core/pull/37237).
  Retained both server endpoint aliases and Brave base-URL instructions. The
  upstream [release listing](https://github.com/brave/go-sync/releases) still
  identifies `v0.1.21` as latest; this does not describe all branch activity.
- Recorded Linux x86-64 as the supported target. Archived the reported MIPS
  cross-build failure and ARM/MIPS validation as deferred pending testing hardware;
  no SQLite driver replacement was selected.
- Updated TODO with accepted later-pass priorities: regression/lifecycle/TLS
  helpers, upgrade safety, Go/SQLite maintenance, govulncheck, ShellCheck, build
  and backup/update helpers, investigation of the unverified excessive-write
  report, and design of an optional chain admission allowlist.
- Strengthened data-safety guidance: consistent backups, synthetic old/new
  database validation, explicit migration decisions, and rollback compatibility
  before deployment. No automatic restoration or changes to live user data.

Scope: documentation only. Reviewed local documentation and public upstream
issue/release metadata; checked intended documentation changes for consistency
and whitespace. No code, configuration, secrets, or private data were inspected;
no builds, runtime tests, tool installs, upstream merges, deployments, commits,
or pushes were performed. Service version remains `0.2`.

## docs - 2026-09-13 17:41 CEST (Europe/Zagreb)

Aligned sync-lite documentation with installed `codex-coding-rules` revision
`2026-09-12.2`. Added local `AGENTS.md`, an open TODO list, and a completed/deferred
work archive. Preserved the tested deployment chapter, historical records, and
release version `0.2`; no new code release was implied.

Clarified the accepted upstream dependency tradeoff: removal notes refer to
external runtime services, not complete removal of their Go dependencies.
Recorded Brave base URL handling, the external certificate-copy/restart workaround,
and the custom-change boundary. Marked the original development recipe and
external release/issue status statements as historical at that stage.

Recorded the user's 2026-05-26 report of successful desktop/phone sync after a
couple of months. Qualified the earlier encryption and test claims by their
observed scope. The May field report was not a new September runtime test.

Flagged future release numbering and source-distribution instructions as
unresolved at that point; the later entry above records their resolution.
Proposed focused helper, regression, lifecycle, maintenance, and recovery work
without implementing it. Validation was documentation reading and review only;
no code/configuration/private data inspection, builds, tests, installs,
deployments, commits, or pushes were performed.

## 0.2 - 2026-02-13 (time/timezone not recorded)

Tested release baseline.

This version marks the current tested state, including:
- real Brave client validation (Debian Brave Flatpak + Android Brave Nightly)
- verified bookmark and tab-group sync in multi-device flow
- integration test suite passing with `GOWORK=off go test ./...`
- finalized Debian/Ubuntu deployment instructions and sample service/env files

## 0.1 follow-up updates - 2026-02-13 (time/timezone not recorded)

Changes made after the initial implementation and included in the `0.2` tested
baseline above. The original record did not assign individual intermediate
release numbers.

- Added optional native HTTPS support in `sync-lite/main.go`:
  - `TLS_CERT_FILE` and `TLS_KEY_FILE` environment variables.
  - If both are set, server starts with `ListenAndServeTLS`.
  - If only one is set, startup fails with explicit config error.
- Updated `sync-lite/README.md` with HTTPS configuration and Let's Encrypt path examples.
- Added deploy/runtime config helpers:
  - `sync-lite/deploy/sync-lite.env.example`
  - `sync-lite/deploy/sync-lite.service.example`
  - `sync-lite/scripts/run-with-env.sh`
- Updated `sync-lite/README.md` with recommended `systemd + EnvironmentFile` setup to avoid repeated shell exports.
- Added explicit SQLite WAL checkpoint behavior:
  - Startup checkpoint (`wal_checkpoint(TRUNCATE)`).
  - Graceful shutdown checkpoint on `SIGINT`/`SIGTERM` (including `Ctrl+C`).
- Added initial `sync-lite` integration test suite in `sync-lite/sync_lite_integration_test.go` covering:
  - unauthorized access handling
  - commit/get-updates roundtrip
  - disabled-chain behavior
  - gzip payload handling
- Expanded integration tests with multi-client scenarios:
  - chain isolation (client A data is not visible to client B)
  - same client-side entity ID committed by different clients without cross-client conflicts
- Updated testing docs to recommend `GOWORK=off go test ./...` for module-scoped test runs.
- Added a full Debian/Ubuntu deployment chapter to `sync-lite/README.md`:
  - DNS/NAT/certificate prerequisites
  - build/install/service setup steps
  - HTTP local test mode on `:8295`
  - HTTPS deployment mode on `:8295`
  - Brave URL examples for both modes
- Updated `sync-lite/deploy/sync-lite.env.example` default `LISTEN_ADDR` to `:8295`.
- Synced deployment docs/templates for consistency with tested flow:
  - `sync-lite/deploy/sync-lite.service.example` now uses `WorkingDirectory=/var/lib/sync-lite`
  - Brave sync URL examples use base URL form (`http(s)://host:port/`) per tested behavior
  - direct endpoint smoke test remains `curl .../command/`
  - env template now uses provider-agnostic TLS file path placeholders

## 0.1 - 2026-02-13 (time/timezone not recorded)

Initial `sync-lite` implementation, based on Brave's original `go-sync` server:
- Original repository: https://github.com/brave/go-sync
- Upstream latest release at initial implementation: `v0.1.21`, by `@johnhalbert`, released on September 18, 2023.
- Source: https://github.com/brave/go-sync/releases

### What was added vs original `go-sync`
- New standalone subproject in `sync-lite/`.
- New lightweight HTTP server entrypoint in `sync-lite/main.go`.
- New primary endpoint `POST /command/`.
- Compatibility alias endpoint `POST /v2/command/`.
- SQLite datastore in `sync-lite/sqlite_store.go` implementing Brave datastore behavior used by command handling.
- In-memory cache in `sync-lite/memory_cache.go` replacing the Redis service.
- Local module file `sync-lite/go.mod` for independent build/run within the fork.
- Self-hosting and Brave endpoint documentation in `sync-lite/README.md`.

### What was removed/simplified vs original `go-sync`
- Removed the external DynamoDB and Redis service requirements, not all inherited Go module dependencies.
- Removed Prometheus instrumentation/metrics and health-check endpoints from the lite service.
- Preserved core sync protobuf flow and auth behavior by reusing existing Brave sync logic.

### Validation notes
- The original review recorded automatic first-run schema initialization via `initSchema(...)` during `NewSQLiteStore(...)`.
- No additional code change was required for schema bootstrap, so that review retained version `0.1`.
