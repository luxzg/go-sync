# Development Setup

Read [AGENTS.md](AGENTS.md) and [README.md](README.md) first. The README deployment
chapter is authoritative for the tested server layout and Brave base URLs.

## Documentation Authority

| Document | Authority and scope |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Current contributor instructions, safety boundaries and project-specific exceptions |
| [README.md](README.md) | Current user-facing behavior and tested installation/update layout; not the upstream root README |
| This guide | Development setup, architecture, helper selection and artifact preparation |
| [TODO.md](TODO.md) | Open work and proposals, not blanket implementation approval |
| [LEGACY_TOKENS.md](LEGACY_TOKENS.md) | Accepted 0.4 limitation and gates for any future cursor/replay design |
| [MANUAL_TESTING.md](MANUAL_TESTING.md) | Operator procedure and success criteria, not proof it has been run |
| [MAINTENANCE.md](MAINTENANCE.md), [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md) | Dated versions, findings, implementation and validation evidence |
| [CHANGELOG.md](CHANGELOG.md), [FINISHED_TASKS.md](FINISHED_TASKS.md) | Timeline and completed/deferred decisions; older branch/status statements remain historical |
| [0.7 release notes](RELEASE_NOTES_0.7.md), [0.6.1 release notes](RELEASE_NOTES_0.6.1.md), [0.4 release notes](RELEASE_NOTES_0.4.md), [0.3 reply draft](RELEASE_NOTES_0.3.md) | Version-scoped summaries; the 0.3 draft is historical, not evidence of a posted reply |

Later explicit decisions supersede older plans, not the historical record itself.
The November master integration supersedes earlier candidate-branch instructions.
The upstream root README describes its DynamoDB/Docker service, not sync-lite.
There is no separate preserved `INITIAL_PROMPT.md`; initial goals and accepted
tradeoffs are recorded in AGENTS and the release/status history. Do not recreate
the service from an old prompt or treat an early proposed layout as implemented.

## Architecture And Decisions

This is a Go HTTP/HTTPS adapter around Brave's existing sync engine, with a
separate optional server-rendered admin UI. Parent auth, command, cache, datastore and generated protobuf packages
are reused at build time through the local parent-module replacement. Keep the
whole fork for source builds; a compiled binary does not load parent Go files
at runtime. A rewrite or dependency-minimization fork of that logic was deferred
to avoid unnecessary protocol divergence for a few self-hosted devices.

The normal request path is:

1. Both endpoint aliases enter the lite HTTP boundary. Brave authentication
   precedes command decoding; authenticated commands require POST. Optional
   chain review admits approved keys only, before reading the sync payload.
2. Wire/decompressed size limits, complete gzip decoding and semantic checks
   protect the reused protobuf command preconditions.
3. The shared cancellable command gate coordinates disabled-chain checks,
   upstream dispatch, interim accounting and cache publication. Upload reads
   happen before the gate; response socket writes happen after it.
4. A request-owned datastore adapter preserves upstream contracts while binding
   cancellation, tombstone accounting, atomic disable/clear and the bounded
   NEW_CLIENT admission sample. The latter must follow upstream's 50/100 limits.
5. SQLite persists chain-scoped entities and metadata; upstream produces the
   protobuf commit/download results. Commit remains per-entry, not atomic-batch.

| Persistent state | Responsibility |
| --- | --- |
| `sync_entities` | Chain-scoped `(client_id, id)` identity, sync metadata and opaque payloads |
| `unique_tags` | Chain-scoped client/server tag reservations |
| `client_item_counts` | Approximate normal/rolling History quota state; not a delivery ledger |
| `sync_clocks` (added in 0.4) | Durable per-chain/type writer watermark, committed with entity changes |
| `chain_review` (opt-in) | Pending, approved and revoked chains. Decisions compare the generation shown in the form against the current row. |
| `chain_review_settings` (0.7, opt-in) | One persistent approval flag and generation. Losing a saved row blocks startup rather than silently opening access. |

The optional About page sends fixed operations over a local Unix socket.
A systemd socket-activated process checks the caller, permission, plan and
publisher signature before replacement. Root-only job state lives separately
in `/var/lib/sync-lite-maintenance/`, not in the service-writable database.
No SSH, sudoers change, remote command or arbitrary download URL is needed.
The privileged helper is not part of the Brave command path.

The main incremental lookup follows `(client_id, data_type, mtime)`. Scalar
progress markers select timestamps strictly greater than the client's marker,
with an upstream 500-entry response budget. The lite adapter also limits page
bytes and requests another poll when a full page leaves later types unvisited.
It preserves existing key spellings without merging historical namespaces:
an ambiguous nonexact match fails closed, and any disabled spelling blocks
the whole key. New timestamps are allocated while
SQLite owns the writer lock. A durable clock, rather than only the maximum
remaining row, preserves the watermark when bounded History expiry removes
the last record of a type. It prevents new omissions, not historical replay;
see [the accepted strategy](LEGACY_TOKENS.md).

SQLite is authoritative. The in-memory Redis-compatible interface is retained
for upstream compatibility, not an external Redis connection. Disposable polling
hints may be discarded; pending quota deltas may not. Do not remove the entire
adapter as though all its contents were optional read caching. WAL, FULL
durability and per-connection settings apply to both build-selected drivers;
queries/schema are shared. One process owns each database.

Brave clients manage chain secrets and encrypted content. Opaque payload storage
does not make IDs, metadata, journals or backups safe to publish. Native TLS plus
the existing EnvironmentFile/systemd workflow was chosen for simple deployment;
no reverse proxy, Docker, metrics service, health endpoint or in-app ACME manager
is required. See [accepted decisions](AGENTS.md#accepted-project-decisions) and
the [implementation map](AUDIT_REMEDIATION.md#implementation-map) before changing
an integration boundary.

## Continuing Development

### Development Continuation / Last Working Context - 2026-12-17

**Last worked on:** Signed first install, adoption and on-demand CLI/LAN
updates. Approval policy is independent of the admin listener.
**Where we stopped:** The operator adopted 0.6.1 into alpha.2, updated
to alpha.3 via web and alpha.4 via CLI, confirmed two-way tabs/history
and retained approval, and approved [stable 0.7](RELEASE_NOTES_0.7.md).
**Intended next steps:** Collect field results after the managed upgrade
to stable. See [TODO](TODO.md); the stable VM results are not a deployment.

Start a new pass by reading the current docs and checking Git state. Preserve
unrelated changes, identify the requested mode/scope, and choose the bounded
next task from TODO. Real deployment/device work needs its own authorization;
legacy replay, optional access control, CI and public release upload are not
approved merely because they appear in planning records. Ordinary completed
passes follow AGENTS' standing commit/push rule unless the user holds them.

For code work, first check installed SDKs in the shared location and inspect
the relevant source/helpers. Go 1.27.5 is the current release and validation
helper pin. Review any future pin
change deliberately; do not run builds/scans or update dependencies during docs-only
work. The December upstream and driver refresh is recorded in [MAINTENANCE.md](MAINTENANCE.md).

A clone contains committed source/docs, not ignored binaries, private working
state or the old chat. November's successful packaging is historical evidence,
not proof that `dist/` exists or still verifies on another machine. During an
authorized release pass, build and verify the intended clean committed revision
with the release helper below. A docs-only update requires no rebuild and must
not be advertised as a rebuilt artifact. GitHub releases are published separately
from the local package build. There is no CI publishing or automatic production
backup/update workflow. Use the README's operator-controlled upgrade procedure.

## Prerequisites

Use a Linux x86-64 build machine for the supported Debian/Ubuntu server target.
Install Git and Go on the build machine, following the
[official Go installation instructions](https://go.dev/doc/install), then check:

```bash
git --version
go version
```

Source builds declare Go **1.26.0** as the module minimum. Release and validation
helpers select Go 1.27.5.
Check the selected compiler rather than assuming which installation is active.
See [MAINTENANCE.md](MAINTENANCE.md) for the dated toolchain record.

In the maintainer's shared workspace, agents use Go installations under `~/sdk/`
and check compatible newer installed versions before code passes. The fixed
helper currently selects `~/sdk/go1.27.5/bin/go`. Review and validate compiler
changes before updating that pin; do not silently fall back to system Go.
With explicit installation approval, `./scripts/install-go-sdk.sh install`
installs the checksum-pinned Linux amd64 SDK and a separate govulncheck
v1.10.0 under `~/sdk/`. It never replaces existing versions.
Shared optional UI tooling is at `~/dev/playwright-tools`. Run
`./scripts/test-review-ui.sh` for the isolated admin UI check. Server tests
do not require Playwright.

For all validation helpers and the optional CGO build, install these development
prerequisites on Debian/Ubuntu if missing:

```bash
sudo apt update
sudo apt install -y git ca-certificates build-essential shellcheck python3 openssl
go install golang.org/x/vuln/cmd/govulncheck@v1.10.0
```

Ensure the chosen Go installation and Go's binary directory are on `PATH`.
Building only the default modernc binary does not require GCC, Zig, Python,
ShellCheck, OpenSSL, or govulncheck. Zig is needed only for the documented
experimental cross-compiler example and is installed separately by its user.

A compatible compiled binary needs no Go installation on the server. VS Code,
Codex, Go generators, and development linters are not runtime requirements.

## Clone, Run, Test, And Build

Clone **this fork**, which includes both the reused upstream sources and
`sync-lite/`. A clone of `brave/go-sync` alone does not include sync-lite.
Use this fork's `master` for development or tag `v0.7` for the release source.
In a directory where you want the source checkout:

```bash
git clone --branch master https://github.com/luxzg/go-sync.git
cd go-sync/sync-lite
git status --short
go mod tidy
```

All remaining commands in this chapter run from `go-sync/sync-lite/`. If you
already have the checkout, enter that directory instead of cloning again. Keep
the parent sources: sync-lite intentionally reuses local upstream packages.
For an existing clean checkout, select and update `master` before building.
Review local changes first; do not discard them to switch or pull.
`go mod tidy` may download dependencies and modify module records; review any
changes rather than treating them as an automatic dependency upgrade.

For a development run:

```bash
export LISTEN_ADDR=127.0.0.1:8295
go run .
```

With the documented defaults, the service listens on port `8295` and creates
`./sync-lite.db` and SQLite journal files. Use an isolated development checkout
and synthetic test data, not a production database or real sync chain. Ensure
the port is available and keep HTTP access local. Stop with `Ctrl+C` before
continuing. For a local Brave test, use the base URL `http://localhost:8295/`,
not `/command/`.

Run the module's tests and build the binary:

```bash
GOWORK=off go test ./...
./scripts/build.sh
./dist/sync-lite-linux-amd64 --version
```

`GOWORK=off` disables workspace mode; the current directory selects the sync-lite
module. Tests do not require a separately running server. The build helper
produces `dist/sync-lite-linux-amd64`, its SHA-256 checksum, and Go build metadata.
It defaults to Linux x86-64 with CGO disabled. The earlier
`go build -o sync-lite .` command also remains valid; the helper is preferred for
a static deployment binary. Cross-compilation alone does not prove runtime support.

For an unmanaged source build, use the [manual systemd instructions](README.md#deploy-on-debianubuntu-start-to-end).
For standard static Debian/Ubuntu x86-64 deployments, prefer the [signed wizard](README.md#signed-installer)
for a fresh host or adoption from 0.5/0.6/0.6.1. On managed systems,
including 0.7 alphas, use the [installed CLI or LAN UI](README.md#later-updates).
Do not install the Python source directly or overwrite a managed binary.

## Validation Commands

The 0.4 remediation series uses `./scripts/validate-remediation.sh` as a stable
approval entry point. With no arguments it prints usage; fixed modes `check`,
`smoke`, `upgrades`, `supplemental`, `build`, and `security` call the existing
helpers using installed Go 1.27.5 from `~/sdk/go1.27.5`. Its security mode uses
`~/sdk/go-tools/go1.27.5/govulncheck`. The full upgrade matrix is listed below.
No mode accepts arbitrary commands,
database paths or revisions, installs tools, or deploys. Build/cache writes,
owned temporary files and loopback processes are the existing helpers' effects;
security also queries the vulnerability database. Review the compiler pin when
changing toolchains. Do not prefix the invocation with environment or shell setup.
Modes `A01` through `A15` run the corresponding focused regressions on both
backends. Mode `format` formats project Go source and the supplemental synthetic
test; unlike validation modes, it intentionally edits those source files.
`A12` is the exception to the focused Go-test modes: it runs smoke, all upgrade
matrices and supplemental checks, rather than succeeding with no matching tests.
Mode `benchmark-clear` measures the default backend clearing 100 synthetic
64 KiB payloads with three iterations; temporary state is helper-owned. It does
not benchmark production data or establish representative disk/SSD behavior.

Mode `followups` runs `TestRemediation...` on default no-CGO modernc and
race-enabled mattn. It covers batch parent-ID mapping, plain/opaque AI Chat
lifecycle and protobuf preservation, soft-quota and History-period boundaries,
root/legacy/future counter states and legacy-token characterization. The tests
use helper-owned synthetic temporary databases only, with no new external tool
or production-state input. Ordinary `check` also discovers these tests; the mode
is a quicker focused check, not a replacement for full validation. The
[legacy-token assessment](LEGACY_TOKENS.md) deliberately preserves current
limitations instead of implementing an unsafe replay.

From `sync-lite/`:

| Command | Scope and effects |
| --- | --- |
| `./scripts/check.sh` | module-cache verification, gofmt check, ShellCheck, vet, default no-CGO tests, race-enabled tests for both drivers, and the invalid-CGO build guard; synthetic temporary databases |
| `./scripts/test-upgrade.sh` | Archives an explicit source allowlist from `0.2` commit `1c0d957`, compiles old/new test executables, tests both drivers and old-version reopen on clean/WAL fixtures, then removes its own temporary files |
| `./scripts/smoke-test.sh` | Builds both drivers in a temporary directory; creates disposable TLS certificates and databases; tests actual loopback HTTP/HTTPS startup, aliases, SIGINT/SIGTERM, persistence, and invalid TLS settings |
| `./scripts/security-check.sh` | Runs govulncheck against both driver configurations; needs network access to the vulnerability database and may download module metadata |
| `./scripts/build.sh` | Builds the preferred static Linux x86-64 binary and metadata in ignored `dist/` |
| `./scripts/build.sh mattn` | Builds the optional CGO binary in `dist/`; requires a suitable C compiler |
| `./scripts/test-session-reconciliation.sh` | Supplemental synthetic SQLite state/retry tests on both backends, including mattn race coverage; accepts no real database input |

The helpers do not install packages, deploy, restart installed services, or read
live SQLite/config/certificate files. Tests use synthetic fixtures. The upgrade
helper requires fork history containing its fixed `0.2` baseline; a shallow
clone may need its history fetched first. The smoke helper additionally needs
Python 3 and OpenSSL, only on the development machine.

**Agent execution versus manual recipes:** the environment-prefix examples below
and in the experimental MIPS instructions describe supported manual overrides.
They are not approved agent invocation patterns. Agents use the fixed
`validate-remediation.sh` modes without shell/env prefixes. A new compiler,
baseline or cross-target mode needs a reviewed bounded helper change during an
authorized code pass; do not improvise an arbitrary-command wrapper. The same
restriction applies to pipelines in operator diagnostic examples.

The supplemental state helper uses Python 3 to generate a Go overlay. It injects
`testdata/session_reconciliation_test.go` into the test build without changing
service sources or writing a test file into the checkout. Run it separately from
`check.sh`; ordinary `go test ./...` does not discover files in `testdata/`.
It has no production database input, repair mode, or deployment step.

The fixed remediation helper's `upgrades` mode checks actual `0.2`, `0.3`,
`0.3.1`, `0.4`, `0.4.1`, `0.5`, all three 0.6 alphas, `0.6`, `0.6.1` and
all four 0.7 alphas independently,
using fresh clean/WAL fixtures for each backend, plus a
cross-driver sequence. Each stage verifies original data before writing through
its actual datastore and reading the new payload back. Older test executables
also verify read/write reopen. The added clock and optional policy objects
are excluded from the core schema comparison. Approved policy persistence
is checked separately on the cross-driver leg.

The lower-level upgrade helper defaults to `1c0d957` (`0.2`). For a manually
selected reviewed baseline, its existing override remains available:

```bash
SYNC_LITE_UPGRADE_BASELINE=287bdec ./scripts/test-upgrade.sh
```

This override selects archived source to compile and run, not a live database.
Use only a reviewed, trusted repository revision. Both matrices keep the same
disposable-fixture safeguards.

Use `GO=/path/to/go ./scripts/check.sh` (and the same override for build, upgrade,
or smoke helpers) to select a specific installed compiler. For govulncheck,
select the compiler through `PATH`; set `GOVULNCHECK=/path/to/govulncheck` if it
is not already found there. No helper silently installs a compiler or scanner.

An optional custom mattn build uses `CGO_ENABLED=1 go build -tags sqlite_cgo .`.
See the [experimental MIPS example](README.md#experimental-mips-build) for target
settings. The `sqlite_cgo` tag intentionally fails when CGO is disabled. Both
drivers must pass the suite after future storage changes. Keep modernc's libc
pin aligned with the exact version required by the selected modernc release.

## Disposable Update Tests

From `sync-lite/`, use `./scripts/test-release-vm.py check`, then
`prepare` (download/checksum a pinned Debian 12 image), `fixtures`
(offline static builds with temporary test-only signing keys), then `test`.
The helper uses disposable overlays, guest-only TLS and SSH credentials,
an isolated release mirror and loopback SSH. No production service or
browser state is used. It needs QEMU, genisoimage, OpenSSH, curl, OpenSSL,
binutils and cached Go modules. KVM is preferred. Fixtures build the pinned
0.6.1 and alpha.4 sources plus the working-tree candidate. Five guests
exercise fresh installation, adoption, alpha.4 to stable via CLI and web
on different channels, and a controlled interruption during backup. The
latter attempts a blocked restart, starts the previous build after the
guard exits and verifies manual recovery without a restore. Keep all VM
inputs ignored and disposable. Review fixtures for each new release.

## Release Artifact Preparation

Run from a clean, committed `master` checkout:

```bash
./scripts/release-artifacts.sh test
./scripts/release-artifacts.sh build
./scripts/release-artifacts.sh sign  # 0.7+ release maintainer only
./scripts/release-artifacts.sh verify
```

For 0.7+, `build` produces unsigned outputs. Only the release maintainer
uses `sign`; `verify` checks the pinned public fingerprint, detached
signatures and exact installer contents without needing a private key.
Keep signing credentials and independent offline backups private. The
one-time `keygen` mode is not a routine build step. Do not regenerate keys
or change the trust pin for a build failure. A new key requires a reviewed
trust transition. Signatures cover the launcher, static amd64 installer,
its URL/digest record and the release manifest binding the static amd64
archive. Other archives are checksum-only. Stable 0.7 builds nine Linux
packages; alphas build only the two amd64 packages. Test both signed
matrices with `./scripts/release-artifacts.sh test`.

Keep `scripts/first-install.sh` byte-identical across releases. Its SHA-256
is pinned in `scripts/release_signing.py`. Changing the script, embedded
public key or allowed origin requires explicit review, not a routine pin
refresh. The launcher accepts one numeric release tag (including alpha.N).
The Ed25519 `.url.sig` covers the canonical GitHub installer URL, newline,
lowercase SHA-256 of the installer, newline. The wizard verifies the same
record and the embedded tag and manifest before enrollment. Runtime updates
do not download or invoke this launcher.

With no arguments the helper prints usage only. These are fixed modes, not an
arbitrary command or database wrapper. It selects `~/sdk/go1.27.5/bin/go` and the
fixed Linux target matrix; no system Go fallback or package
installation. Prerequisites are the SDK, cached verified modules, Python 3,
GCC, binutils (`readelf`) and the existing smoke requirements (OpenSSL). Missing
modules fail offline rather than rewriting module records or upgrading packages.

`build` compiles from an isolated checkout of the selected committed revision;
ignored files or tracked local changes hidden by index flags cannot enter it.
It refreshes the raw binaries and prepares versioned `.tar.gz` handoffs,
committed-source archive, linked-module/Go license notices, source links,
build/runtime reports and checksums in ignored `dist/`. It rejects a dirty
checkout, unsafe output symlinks, unexpected source identity and mismatched
archive binaries. Only intended committed files are included; local `.env`,
SQLite state, Git metadata, private work and credentials are not packaged.
The publication checksum is written last, so a partial set does not pass verify.

Both exact amd64 archived binaries run through the synthetic HTTP/HTTPS, signal,
restart and persistence smoke before local publication. The preferred modernc
binary must have no shared-library dependencies. The optional mattn build uses
the local C toolchain; its required GLIBC symbol versions and dynamic-library
report are in `.runtime.txt`/packaged `RUNTIME.txt`, not an assumption of universal
Debian/Ubuntu compatibility. Static Linux cross-builds get target metadata and
linkage checks. Cross-build success does not establish hardware or browser sync
compatibility. The matrix does not produce a MIPS package.

`verify` rechecks checksums, source revision, build identity, target/backend,
safe archive structure and packaged/raw binary equality without installing or
running a service. `test` uses only synthetic temporary files for helper
regressions. The helper never tags, uploads, deploys, installs, changes services
or touches production state. Finish commits before final packaging to embed the
clean final revision. Local artifacts remain ignored, not pushed as source.
The regular `check.sh` also runs the packaging helper regressions, including
the ignored/index-hidden source-input case; no application is built by that
test mode itself.

### Publish On GitHub

For authorized publication only, use the separate `gh` helper from `sync-lite/`
after building and verifying the final committed `master` revision. It uses
the operator's authenticated `gh` and Git setup for `luxzg/go-sync`. Without a
mode it shows usage; publication accepts no remote, file, version, or command overrides.
The separate, explicitly authorized `retire-alpha OLD_TAG NEW_TAG` mode
deletes only an older 0.6 prerelease and its downloadable assets after verifying
that its successor is public. It preserves the old Git tag and stable release.

```bash
./scripts/github-release.py check
./scripts/github-release.py push-tag
./scripts/github-release.py draft
./scripts/github-release.py verify
./scripts/github-release.py publish
./scripts/github-release.py roundtrip  # 0.7+; anonymous download and verification, not installation
```

`check` reads the repository and release state. `push-tag` creates the annotated
version tag and pushes it with `master` atomically, without force. `draft`
uploads the fixed public asset set and can resume missing uploads; mismatched
assets are never overwritten. `verify` compares GitHub's SHA-256 digests with
local bytes. Only `publish` makes the verified draft public. An explicit
`-alpha.N` version is published as a prerelease with latest disabled; the
helper checks that the stable latest release is unchanged. Stable publication
requires explicit approval. None of these modes deploys the server.

For an authorized correction to a published description, commit and push
the updated `RELEASE_NOTES_VERSION.md` on `master`, then run
`./scripts/github-release.py notes`. It only edits the body for the current
version. It stops if the existing text differs from both the tagged and
corrected notes. Never retag or rebuild a release for a text correction.

## Optional VS Code Setup

Open the full fork checkout in VS Code and install the Go extension published by
Go Team at Google / go.dev. Codex is optional. There is no need to regenerate
sync-lite or install code-generation tools just to build the existing service.

For persistent local environment settings, use the documented
[`scripts/run-with-env.sh` workflow](README.md#option-b-local-script-for-non-systemd-runs).
Keep local `.env`, binaries, SQLite artifacts, and any credentials out of commits.
Sanitized `.env.example` templates remain tracked.

## Maintenance And Release Work

- Follow the [upstream-sync policy](AGENTS.md#syncing-the-fork-with-upstream).
  The fork is `luxzg/go-sync`, upstream is `brave/go-sync`. Review official
  upstream commits monthly, not just releases, and merge only after approval.
  Our custom adaptations remain inside `sync-lite/`; merging official upstream
  changes outside that folder is permitted. Discuss custom conflict resolutions.
- Before code changes, record the actual Go/toolchain and dependency versions,
  including the SQLite driver and embedded engine. Review official release notes
  and advisories before proposing compatible upgrades. Updating Go locally does
  not update an existing deployed binary.
- Use the validation helpers above, including govulncheck and ShellCheck. The
  October baseline is in MAINTENANCE; refresh it monthly and after advisories.
- Require the [data-safety checks](README.md#upgrading-safely) before binary or
  SQLite updates. Use synthetic prior-version fixtures, establish migration and
  rollback compatibility, and back up consistent real state before deployment.
- The operator approved the existing chain and saw history sync on alpha.2,
  then approved alpha.3 for [stable 0.6](RELEASE_NOTES_0.6.md) and reported
  deploying 0.6, then 0.6.1 with approval intact. Docs-only changes keep the version.
  Prepend dated changelog entries with time and timezone. Review intended changes
  with `git diff --check` and `git status --short`. Standing user authorization
  covers committing and pushing completed authorized passes unless explicitly
  held. If push fails, ask the user to push; never force-push to work around it.

Prioritized helpers, regression tests, maintenance, and optional features are in
[TODO.md](TODO.md). MIPS/ARM validation is deferred in
[FINISHED_TASKS.md](FINISHED_TASKS.md#deferred--out-of-scope-by-decision).

## Historical Setup Notes

The original February 2026 workflow installed Go 1.26.0 manually under
`/usr/local/go`, added it to the shell PATH, installed `gowrap` and
`golangci-lint`, cloned `brave/go-sync`, and used VS Code with the Go extension
and Codex to create the new `sync-lite/` subfolder. It then ran `go mod tidy` and
built the new module. These are historical steps, not current prerequisites or
instructions to recreate the implementation. The current recipe above clones
the fork containing the completed subproject instead.
