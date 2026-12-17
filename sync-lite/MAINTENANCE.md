# Maintenance Record

## 2026-12-17: stable 0.7

Promoted alpha.4 with only the server version changed. Same upstream
revision, Go 1.27.5, SQLite 3.54.1 and updater. No migration from alpha.4.
See [signed setup](README.md#signed-installer), [managed updates](README.md#later-updates)
and [manual upgrades](README.md#manual-binary-upgrade).

Five disposable Debian 12 amd64 KVM guests passed with a guest-only
mirror and disposable keys: fresh setup, adoption from 0.6.1, alpha.4
to stable via CLI (stable channel) and web (testing channel), and an
interrupted backup. A restart attempt was blocked during backup. Recovery
refused a stopped service, then recognized the restarted previous build
without restoring data. This was an injected interruption before SQLite
verification, not an abrupt power loss or a partial binary replacement.

All 90 upgrade/reopen cases across 15 old versions, Go checks, both race
suites, ShellCheck and the browser fixture passed. The stable packaging
tests initially misreported simulated cross-build targets as amd64.
Corrected the fixture; all 97 helper tests passed without changing the
verifier. Govulncheck 1.10.0 reported no findings for either backend
(December 16 database). The operator's [field tests](README.md#validation-results-real-device-testing)
were on the alphas, not the stable build.

## 2026-12-17: 0.7-alpha.4 CLI update rehearsal

Four disposable Debian 12 amd64 KVM guests passed: CLI and LAN web
updates from alpha.3, a fresh launcher install and adoption from 0.6.1.
Tests used a guest-only mirror and disposable keys. Upgrade checks verified
backup contents, a synthetic SQLite row and running identity after restart.
No application change beyond the version; no migration from alpha.3.

All 84 clean/WAL upgrade and reopen cases passed across 14 baselines.
Go 1.27.5 checks, both race suites, ShellCheck, 88 helper tests and the
browser fixture passed. Govulncheck 1.10.0 reported no findings for either
backend (December 16 database). The operator CLI test is separate.

## 2026-12-16: 0.7-alpha.3 update rehearsal

Only the application version changed from alpha.2. Disposable Debian 12
amd64 guests updated from the tagged alpha.2 source through CLI and LAN
web confirmation against a guest-only mirror. Both checked backup contents,
the retained SQLite row and running identity across restart. The 78-case
database matrix, Go checks, 88 helper tests, ShellCheck and browser fixture
passed. Govulncheck reported no findings for either backend. The operator's
alpha.2 field check is separate; real alpha.3 deployment is not assumed.

## 2026-12-16: 0.7-alpha.2 launcher validation

Four isolated Debian 12 amd64 KVM guests passed: CLI and LAN web upgrades
from pinned alpha.1 source, plus launcher installation on a fresh host and
on 0.6.1. Both launcher runs used real curl, a guest-only HTTPS mirror and
disposable signing keys. Checked enrollment, startup and restart, and
verified retained backups and synthetic rows on upgrade. No live data.

The database matrix passed 72 clean/WAL upgrade and rollback cases through
alpha.1. Both SQLite smoke tests, Go checks, ShellCheck and 88 helper tests
passed. The browser fixture initially attempted to reload during a redirect;
after waiting for the new approval state, two runs passed. Govulncheck
reported no findings on either backend using the December 11 database.
No upstream or toolchain change. Public asset verification is a separate
post-publication step. No operator deployment is assumed.

## 2026-12-16: 0.7-alpha.1 signed delivery

Kept Go 1.27.5, the SQLite drivers and the parent revision unchanged.
The shared govulncheck 1.10.0 reported no vulnerabilities for either
backend (database dated December 11). The synthetic matrix passed 66
upgrade/rollback cases across eleven baselines through 0.6.1, clean and
WAL. Both drivers passed protocol smoke and supplemental tests. Disposable
desktop/mobile browser tests exercised approval changes, update confirmation
and reauthentication without submitting a second installation.

Debian 12 amd64 KVM: tested fresh loopback installation and CLI update,
plus adoption of 0.6.1 with a synthetic SQLite row, then a LAN HTTPS
web update. Verified retained backups, row contents, restart and running
binary identity. Requests used a guest-only TLS release mirror, disposable
keys and a version-only second build, not a second published release.
No live user data, production upgrade, Ubuntu VM or Brave field validation.
See [preview instructions](README.md#signed-installer-preview).

## 2026-12-13: 0.6.1 review and release checks

The Go 1.27.4 scan reported [GO-2026-7037](https://pkg.go.dev/vuln/GO-2026-7037),
[GO-2026-7038](https://pkg.go.dev/vuln/GO-2026-7038) and
[GO-2026-7052](https://pkg.go.dev/vuln/GO-2026-7052). A scanner call path
does not establish that the specific operation is exposed. With approval,
installed checksum-verified Go 1.27.5 beside the older SDK and built the
shared govulncheck v1.10.0. Both backend scans then reported no vulnerabilities.
No language minimum, driver version or upstream revision change. The existing
zerolog dependency is now direct to suppress upstream clear-operation IDs.

On Linux x86-64, formatting, ShellCheck, vet, module verification, no-CGO tests,
both race suites, the invalid-CGO guard, 27 packaging/operator tests, synthetic
supplemental checks, and the isolated browser UI check passed. HTTP/HTTPS,
both routes, persistence and shutdown smoke passed on both drivers. The
10-baseline matrix passed all 60 clean/WAL and native/cross-driver scenarios,
including reopen with stable 0.6. Both current drivers reported SQLite 3.54.1.
The review schema change is additive and only initialized when enabled.

Updater tests used temporary SQLite fixtures and simulated systemd calls.
They do not prove host-specific systemd behavior. No live chain, production
database, service update or hardware test on other architectures was involved.
These checks do not repair historical token omissions. See the
[release notes](RELEASE_NOTES_0.6.1.md) and [open checks](TODO.md).

## 2026-12-07: stable 0.6 promotion

The operator approved alpha.3 for stable release. The only Go source change
from the tagged alpha.3 is the version string; dependencies, upstream source,
and Go 1.27.4 are unchanged. Both SQLite race suites and the clean/WAL matrix
passed, including 0.5 and all three alphas. The synthetic browser UI check
passed and govulncheck reported no reachable vulnerabilities with either
backend. Full-matrix packaging follows the 0.5 target list: native validation
on x86-64, cross-builds only elsewhere. No stable field deployment is claimed.

## 2026-12-07: 0.6-alpha.3 admin refresh

Go 1.27.4 and dependencies are unchanged. Both SQLite race suites, the
clean/WAL upgrade matrix including the tagged alpha.2, and the synthetic
protocol/approval checks passed. The loopback HTTPS browser check exercised
sign-in, help, revoked filtering, and logout at desktop and mobile widths.
Govulncheck reported no reachable vulnerabilities with either driver. The
operator confirmed alpha.2 history sync after approving the existing chain;
the [alpha.3 UI](RELEASE_NOTES_0.6-alpha.3.md) has not been field-tested.

## 2026-12-07: 0.6-alpha.2 review labels

Synthetic upgrades include the published alpha.1 review schema, clean and
committed-WAL snapshots, cross-driver approval and reopen with the older
binary. The new `./scripts/test-review-ui.sh` checks keyboard and emulated
touch on the rendered admin page using the shared Playwright installation.
No live database or browser profile is used. See the [LAN test](RELEASE_NOTES_0.6-alpha.2.md).

## 2026-12-07: 0.6-alpha.1 chain approval

The full checks passed on Go 1.27.4, including both SQLite race suites,
HTTP/HTTPS smoke checks and offline prerelease updater tests. Govulncheck
reported no reachable vulnerabilities for either driver. The clean/WAL
upgrade matrix now includes the actual tagged 0.5 source; the cross-driver
legs enable approval and confirm older binaries can still read the sync
data. Older versions do not enforce approvals. No dependency or parent
update was made. LAN deployment, browser retry timing, and an actual
backup-first operator update remain field checks; see the
[alpha guide](RELEASE_NOTES_0.6-alpha.1.md).

## 2026-12-05: sync-lite 0.5 Release Preparation

Reviewed 23 new official Brave commits since `71f27af` and merged
[`76745a6`](https://github.com/brave/go-sync/commit/76745a639255f81c5a4a3d5093d6a3f0fa53f50e)
with operator approval. Parent sync-command changes and inherited AWS module
updates came from that merge. All custom release changes stay in `sync-lite/`.

The build/validation pin is Go 1.27.4; the module minimum remains 1.26.0.
Modernc v1.64.0 uses its required libc v1.80.1; the optional mattn backend uses
v1.14.53. Both select embedded SQLite 3.54.1. Protobuf remains v1.36.12.
No Node runtime is required. The shared govulncheck 1.10.0 found no reachable
vulnerabilities in either Go configuration, using the database dated
2026-12-04 21:12:45 UTC. That result does not cover every native SQLite issue.

The full check passed, including both race suites, formatting, ShellCheck, vet,
the invalid-CGO guard, and module verification. The upgrade matrix passed on
isolated clean and committed-WAL databases from 0.2, 0.3, 0.3.1, 0.4, and 0.4.1.
The [release notes](RELEASE_NOTES_0.5.md) distinguish native checks from
experimental cross-builds. No production
data upgrade, legacy-token replay, or existing-browser-profile change is part
of release preparation. Review again monthly or after relevant advisories.

## 2026-11-20: Go 1.26.11 Security Rebuild

Selected the installed Linux amd64 Go 1.26.11 SDK for 0.4.1 release builds and
validation. The [Go release notes](https://go.dev/doc/devel/release#go1.26)
list fixes in `net/http`, cgo, the Go command, the compiler and the linker.
This pass leaves the Go 1.26.0 module minimum, dependency versions, upstream
revision, and SQLite schema at their existing values. The broader November
upstream/driver review remains in [TODO.md](TODO.md).

Govulncheck 1.8.0 reported no vulnerabilities in either source configuration
with Go 1.26.11 (database timestamp 2026-11-11 02:51:11 UTC). The full checks,
both SQLite race suites, supplemental synthetic tests, and clean/WAL upgrade
and reopen matrices from 0.2, 0.3, 0.3.1 and 0.4 passed. Operator validation and
MIPS/ARM checks remain open. Follow the
[backup-first upgrade instructions](README.md#upgrade-to-04) to replace the
installed binary and restart the service.

## 2026-11-13: Release Evidence Clarification

The recorded 2026-11-06 completion identifies `da0c613` as the final 0.4 source
revision, after preparation commit `3e6f761`; final packaging and verification
were reported complete. The older instruction below to rebuild after the
documentation commit belonged to that release sequence, not an outstanding
uncompleted remediation step.

This documentation review did not inspect or verify local artifacts, run builds
or scanners, refresh dependencies/upstream, or access the installed service.
Ignored outputs are not part of a fresh clone. Before a future authorized distribution, verify
the intended source/artifact identity using the documented release workflow;
do not infer current integrity or deployment from historical completion.
The operator-tested version remains 0.3.1 until a newer field result is supplied.

## 2026-11-06: Final 0.4 Artifact Verification

The prepared master integration (`3e6f761`) passed release build and independent
verification, including both exact packaged binaries through the synthetic
HTTP/HTTPS/signal/restart/persistence/TLS/integrity smoke. Seven packaging-safety
tests and final full/race checks pass. All raw, archive, metadata and source
checksums verify. Fresh default/optional binaries report 0.4 and Go 1.26.10.

The modernc deployment binary has no shared-library dependencies. The optional
native mattn binary requires `libc.so.6` and GLIBC symbols through 2.34; its
runtime report is part of the handoff. No native MIPS/ARM or real-browser pass
is implied. Rebuild after this documentation commit so the final ignored
manifest/build information identifies the final committed master revision.
Historical-token limits remain accepted unrepaired; the live server is untouched.

## 2026-11-06: Master Integration And Artifact Preparation

User-approved fork-local fast-forward of the 22-commit remediation series into
`master`, followed by current-doc alignment and fixed artifact preparation.
No fresh upstream/dependency/schema/runtime change. Historical token omissions
are explicitly accepted unrepaired; operator-tested version remains 0.3.1.

After the laptop restart, the worktree was clean and the fast-forward retained.
Reran full check (including both races), all archived 0.2/0.3/0.3.1 clean/WAL
upgrade/read-write/reopen matrices, supplemental and HTTP/HTTPS smoke checks,
and both govulncheck configurations successfully. Go 1.26.10 remains selected
from `~/sdk/`; no tools were installed or upgraded. Scanner database update:
2026-11-05 23:49:57 UTC. Release-helper tests use synthetic files only.

The artifact helper builds the preferred static modernc and optional native
CGO Linux amd64 binaries from clean committed source. It records native runtime
requirements rather than assuming CGO portability, packages source/notices and
sanitized examples, and verifies/smokes exact packaged bytes before completing
local outputs. Final build evidence follows after the preparation commit.
No service, browser profile, phone, production SQLite/config/certificate or
private archive was accessed. Field validation and MIPS/ARM remain separate.

## 2026-11-06: Local Remediation Follow-Ups

Completed local protocol/quota coverage and the legacy-token assessment for
candidate 0.4; see [evidence](AUDIT_REMEDIATION.md#local-remediation-follow-ups)
and [strategy](LEGACY_TOKENS.md). No production source, module record, driver,
SQLite schema, configuration, installed service or upstream revision changed.
Go 1.26.10 remains the newest installed SDK in `~/sdk/` and the helper's selected
compiler. The November/October component versions below remain unchanged.

Passed `validate-remediation.sh followups`, full `check`, `A12` (HTTP/HTTPS,
all three actual archived clean/WAL upgrade matrices and supplemental checks),
`security` for both drivers and default static `build`. Both scanners reported
no vulnerabilities found; the vulnerability database update reported was still
2026-11-05 23:49:57 UTC. These are local synthetic/scanner results, not field
validation or a fresh latest-release/upstream maintenance review.

No replay/retimestamping of existing entities is implemented. Candidate remains
0.4; operator-tested release remains 0.3.1. Real-browser/MIPS/ARM validation and
the optional backlog remain separate. The strategy assessment explicitly defines
client evidence and data/rollback gates before any future cursor/replay change.

## 2026-11-06: sync-lite 0.4 Candidate

Scope: audit remediation inside `sync-lite/`, not deployment, dependency
upgrades or an upstream merge. Candidate branch: `audit-remediation-0.4`.
All original upstream files remain unchanged from the pre-pass fork; incorporated
official revision remains `71f27af460f4524a1d4dac4c35d8e7ef2a072c50`.
No claim is made that upstream or driver releases were refreshed in this pass.

Selected compiler: installed Go **1.26.10** from `~/sdk/`, rather than shell
Go 1.26.8. User-managed shared SDK locations and optional Playwright tooling are
documented in AGENTS/DEVELOPMENT_SETUP. ShellCheck 0.11.0, GCC 16.2.0 and
govulncheck 1.8.0 were available. Modules/versions remain unchanged: modernc
1.60.1, required libc 1.77.1, mattn 1.14.52, protobuf 1.36.12 and Go minimum
1.26.0. Actual upgrade tests report embedded SQLite **3.53.4** on both current
drivers and **3.49.2** in archived 0.2.

Both govulncheck configurations returned **No vulnerabilities found**, using
Go 1.26.10. The database update reported during the pass was
2026-11-05 23:49:57 UTC. This is a dated source/package vulnerability check,
not a guarantee about native SQLite, all threats or experimental architectures.
Module-cache checks report all downloaded modules verified. No dependency files
were rewritten, installed tools upgraded, or global configuration changed.

Validation uses the fixed `scripts/validate-remediation.sh` entry point: full
format/ShellCheck/vet/tests, both race suites, no-CGO default/invalid-tag checks,
real-process HTTP/HTTPS and signal/restart smoke, supplemental synthetic state,
and actual 0.2/0.3/0.3.1 upgrade/read-write/reopen matrices. Each backend receives
an independent clean and committed-WAL fixture; a cross-driver sequence is extra.
Original objects/rows/BLOB/NULL values are checked before each stage's datastore
write/readback. Only `sync_clocks` is an allowed schema addition, separately
tested for lifetime, rollback, concurrent handles and legacy retention cleanup.

See [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md) for per-finding evidence,
integration follow-ups and measured clear-data allocations. Independent review
was static and did not claim to run the coordinator's tests. All data and TLS
material were synthetic and helper-owned; no installed server, browser profile,
phone, user diagnostics or credentials were accessed.

Remaining operator work: consistent backup, reviewed binary update, verify loaded
version, then real two-device checks. MIPS/ARM remain untested. Old scalar-token
ties are not replayed automatically; approximate quotas/root offsets remain.
Normal explicit History expiry can retire already-hidden old rows after upgrade.
Follow the existing monthly upstream/dependency review TODO separately; no
automatic merge, package upgrade, deployment or restore is authorized here.

## 2026-10-19: sync-lite 0.3.1

`0.3.1` adds opt-in, bounded `SYNC_LOG_CONFLICTS=1` diagnostics for missing-record,
version-mismatch, and duplicate-insert conflicts. Logs include only operation,
reason, and numeric data type. Diagnostics are disabled by default and do not
change authentication, write acceptance, the database schema, or stored data.

Go remains 1.26.9. Dependencies, embedded SQLite, and official upstream revision
are unchanged from the baseline below. Added protocol tests cover remote
bookmark edits (plain and opaque encrypted), incremental polling, stale-version
rejection and fresh-version retry, and saved groups/tabs from both devices.

Validation passed on both Linux x86-64 backends: the full check helper including
race tests, diagnostic privacy/disabled-mode/rejection-preservation/rate-limit/
capacity/concurrency tests, HTTP/HTTPS lifecycle smoke checks, and govulncheck.
Both actual archived `0.2` (`1c0d957`) and `0.3` (`287bdec`) passed the synthetic
upgrade/read-write/rollback matrix through both `0.3.1` backends, with clean
databases and committed-WAL recovery. Runtime fixtures were synthetic. These
checks do not establish compatibility with every browser or platform.

## 2026-10-19: sync-lite 0.3

Supported deployment target: Debian/Ubuntu Linux x86-64. The preferred build uses
modernc with CGO disabled; the optional mattn backend was also tested on Linux
x86-64. MIPS and ARM builds/runtime were not tested.

### Upstream

Reviewed and integrated official `brave/go-sync` master at
[`71f27af460f4524a1d4dac4c35d8e7ef2a072c50`](https://github.com/brave/go-sync/commit/71f27af460f4524a1d4dac4c35d8e7ef2a072c50).
The previous fork baseline was `1c0d957` (documentation from September; its sync
code was still based on the February checkout). Official upstream files were
incorporated unchanged. The merge preserves fork history; our custom adaptations
remain inside `sync-lite/`.

Relevant upstream changes include case-insensitive blocked-key checks, command
refactors, AI Chat protobuf definitions, DynamoDB clear-data fixes, and module
updates. Sync-lite adapts the datastore's new `maxSize int` signature and calls
the high-device-limit environment loader explicitly. Generic SQLite BLOB/type
storage requires no schema change for the added protobuf definitions. Actual
AI Chat browser synchronization has not been validated.

### Toolchain And Dependencies

| Component | Checked/selected version |
| --- | --- |
| Build and test compiler | Go 1.26.9, Linux amd64 |
| Module minimum | Go 1.26.0 |
| Default modernc SQLite driver | `modernc.org/sqlite v1.60.1` |
| Required modernc libc pin | `modernc.org/libc v1.77.1` |
| Optional mattn SQLite driver | `github.com/mattn/go-sqlite3 v1.14.52` |
| Embedded SQLite, both selected drivers | 3.53.4, verified through `SELECT sqlite_version()` |
| Previous 0.2 embedded SQLite | 3.49.2, verified with archived source |
| Protobuf | `google.golang.org/protobuf v1.36.12` |
| GCC | 16.2.0 |
| ShellCheck | 0.11.0 |
| govulncheck | 1.8.0 |

The shell's default Go was 1.26.8; checks explicitly selected the already
installed 1.26.9 patch. [Official Go downloads](https://go.dev/dl/) also list
Go 1.27.2; this pass kept the supported 1.26 series rather than changing compiler
series unnecessarily. The host's `sqlite3` package is not the embedded engine in
either default driver build.

Modernc's release requires Go 1.26 and its exact libc pin; do not independently
upgrade libc just because a newer version is available. Release requirements
were checked against the downloaded module's `go.mod` and changelog. The new
modernc and protobuf tags, and the mattn tag, were checked through the Go registry.

The complete module graph was checked with `go list -m -u all`. Many inherited
AWS/Redis/Prometheus and parent-server modules have newer releases; they remain
at the official parent graph's selections unless this pass's direct driver
dependencies require a higher version. This avoids an unrelated dependency
refactor. Deprecated `github.com/go-chi/chi` v4 and retracted
`github.com/gomodule/redigo` appear in the inherited graph, but `go mod why -m`
reports that the sync-lite module does not need them. The same check showed
`golang.org/x/net` is not needed by this module's package graph.

Both source configurations returned **No vulnerabilities found** from
govulncheck, using Go 1.26.9. The queried vulnerability database reported an
update time of 2026-10-08 22:31:09 UTC. This is a dated scanner result for these
builds, not a full security audit or proof about unreported/native SQLite bugs.

SQLite itself has released [3.54.1](https://sqlite.org/changes.html), newer than
the 3.53.4 bundled by both latest selected driver tags. Its notes include a
32-bit heap-buffer fix; applicability to the experimental MIPS build needs
review before it is promoted for production. The release notes say 64-bit builds
are unaffected by that particular problem. Track driver updates and upstream
[SQLite vulnerability information](https://sqlite.org/cves.html); do not patch
generated SQLite internals ad hoc or infer coverage from govulncheck alone.

### Validation

- The unchanged `0.2` integration suite passed before implementation.
- `scripts/check.sh`: formatting, ShellCheck, vet for both drivers, default
  no-CGO tests, race-enabled suites for both drivers, and rejection of
  `sqlite_cgo` with CGO disabled passed. `go mod verify` verified all modules.
- New storage regressions cover per-connection WAL/timeout/synchronous=FULL, first-run schema,
  records/counts/disabled chains across reopen, conflicts and rollback, stale
  updates, deletion, pagination/filtering, chain-scoped clear-data, legacy schema,
  checkpoint busy results, and literal filenames containing URI punctuation.
- New protocol tests cover duplicate-tag rejection/count preservation, two
  same-chain devices with distinct identities, persistence after reopen,
  new-client/Nigori roots, and case-insensitive blocked-key checks.
- `scripts/test-upgrade.sh`: archived `0.2` -> `0.3` modernc -> `0.3` mattn ->
  `0.2` read/write/reopen checks passed for clean and committed-WAL fixtures.
  Schema, metadata, BLOB bytes, row counts, integrity, and writes were checked.
  No schema or data migration is required for the unchanged application schema.
- The upgrade test initially confused an empty BLOB represented as a nil byte
  slice with SQL NULL in JSON. The fixture comparison now tags BLOB values and
  compares their exact hex bytes, preserving the NULL/empty distinction. The
  corrected cross-driver matrix passed; no stored-data repair was needed.
- Mattn's default synchronous=NORMAL differs from the existing modernc build.
  Both adapters explicitly select FULL to preserve durability; the upgrade
  helper also verifies FULL in the actual archived `0.2` build. The documented
  `:memory:` store special case remains supported for isolated development use.
- `scripts/smoke-test.sh`: real-process version output, HTTP/HTTPS and both URL
  aliases, SIGINT/SIGTERM, persisted synthetic data, restart, and incomplete TLS
  configuration checks passed for both backends. Certificates were disposable.
- `scripts/security-check.sh`: both govulncheck runs passed.

All runtime checks used helper-owned synthetic state. No real browser profiles,
sync chains, production databases, secrets, or installed services were accessed.
The September `0.2` field results remain in README; `0.3` home-server/browser and
MIPS router validation still require operator feedback.

Next routine review: November 2026, or earlier after a relevant advisory. Record
the checked revisions, exceptions, and outcomes here; do not perform unattended
upgrades or automatic restores.

### Community Feedback Reviewed

Read the public comments in [Brave issue #393](https://github.com/brave/go-sync/issues/393)
and [fork discussion #1](https://github.com/luxzg/go-sync/discussions/1).
The normal web tool could not load the discussion; its public HTML was fetched
directly and the visible discussion bodies were read. The exact new MIPS comment
was supplied by the user; the issue web view did not independently resolve its
anchor.

Feedback includes successful user tests, MIPS driver limitations, possible extra
writes, public-chain admission control/mTLS, downloadable binaries, optional
container packaging, repository discoverability/upstream integration, other
Chromium browser integration, and browser profile export/import. Driver choice
and build instructions are addressed in `0.3`; unresolved items are scoped in
TODO. No public replies were posted and no browser/client changes were made.
