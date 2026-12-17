# sync-lite

A small self-hosted Brave Sync server for Debian/Ubuntu Linux x86-64.
No Go installation, Docker, Redis or external database needed on the server.

**[Stable release: v0.7](https://github.com/luxzg/go-sync/releases/tag/v0.7)**
adds a signed setup wizard and backup-first updates from the command line
or an optional LAN admin page. [What's new](RELEASE_NOTES_0.7.md) · [Changelog](CHANGELOG.md)

- **New server or standard 0.5, 0.6 or 0.6.1 install:** use the [signed installer](#signed-installer) once.
- **Already managed, including 0.7 alphas:** skip setup and [update via CLI or web](#later-updates).
- **Custom layout or another architecture:** use the [manual downloads](#download-a-release).

This is a fork of https://github.com/brave/go-sync.
All custom modifications are contained within `/sync-lite/`; official upstream
updates may also be merged into the fork.

Get the source from [luxzg/go-sync](https://github.com/luxzg/go-sync/tree/master/sync-lite).
Supported server target: **Debian/Ubuntu Linux x86-64**. Other Linux builds are
available for community testing. See the [download table](#download-a-release)
and [experimental MIPS build option](#experimental-mips-build).

<a id="signed-installer-preview"></a>
<a id="install-or-update-with-one-command"></a>

## Signed Installer

Use this route for the static modernc build on Debian/Ubuntu x86-64 with
systemd, Bash, curl, Python 3.10+, OpenSSL 3 and CA certificates. You don't
need a GitHub account. Keep both ports on a trusted network during setup.

### First Install Or Adoption

**New server:** For remote devices, prepare DNS, firewall rules and a
matching TLS certificate first. The wizard can also start a localhost-only
test or leave the service stopped for later configuration.

**Upgrading from 0.5, 0.6 or 0.6.1:** The wizard stops sync and **automatically
creates and verifies its own backup** before replacing the server. As an
extra precaution, we recommend a separate [consistent backup](#upgrading-safely)
before you start.

Pause scheduled restarts, certificate jobs and other database writers. Make
sure the standard static service is running when you launch the wizard so
it can detect your installation. Allow space for the wizard's backup and an
extra database copy. Do not use the old standalone updater, overwrite the
binary first or rerun setup on an already managed server.

**Download, verify and run once.** Use Bash and curl. Confirm the public-key
fingerprint below through an independent trusted channel first. Open a root
shell with `sudo -i`. Use a private, trusted directory where `release.pub`,
`first-install.sh` and `first-install.sh.sig` don't already exist as files
or links. Paste these five lines together:

```bash
tag=v0.7
curl -q -fsSLO --proto '=https' --max-redirs 3 --max-time 60 --max-filesize 65536 --fail-early "https://github.com/luxzg/go-sync/releases/download/$tag/{release.pub,first-install.sh,first-install.sh.sig}" &&
echo '9c7ba92bdbc2f4cd46329709359d35b9578297d7168d2c9dcf5944c8ea91d628  release.pub' | sha256sum -c - &&
openssl pkeyutl -verify -rawin -pubin -inkey release.pub -in first-install.sh -sigfile first-install.sh.sig &&
bash first-install.sh "$tag"
```

Stop on any error. The signed launcher fetches the installer for the exact tag
and checks its signature before starting the wizard. The wizard asks before
installing or adopting an existing server. A conflicting trust key stops setup.
Type `exit` when done. Keep a verified copy of `first-install.sh` if you
want to reuse it for another host. It is not tied to this version.

On a **fresh install**, choose whether to enable the LAN admin UI and,
separately, web updates. Keep the stable channel unless you want prereleases.
For HTTPS, supply a matching PEM chain and unencrypted private key at
persistent paths the service account can read. The admin UI requires HTTPS,
a separate LAN address and port, and a hostname covered by the certificate.
[Chain approval](#optional-chain-review) is a separate choice after login.

If you selected **configure later**, complete the [environment file](#4-create-env-config-http-test-or-https-production),
then run:

```bash
sudo systemctl enable --now sync-lite
sudo /usr/local/sbin/sync-lite-admin recover
```

For **adoption**, confirm the detected version and target. The wizard
stops sync, verifies a backup, installs the server and maintenance helper,
then restarts. It keeps existing sync data, configuration and approval
decisions. If legacy review is on, it offers to enable web updates.

Check `sudo /usr/local/sbin/sync-lite-admin status`. Both installed and
running versions should be `0.7` and the job should say `succeeded`.
For a new chain, [configure Brave with the base URL](#7-configure-brave-sync-url).
For an existing chain, keep your URL and devices. [Verify two-way sync](MANUAL_TESTING.md).

### Later Updates

Use **one** of the following on a managed installation. Updates are manual:
there is no scheduled check. Opening About or running `status` reads local
state only. Checks and updates contact GitHub. Avoid overlapping updates,
other writers or scheduled restarts, and keep your last good backup.

**CLI** (works even with the admin UI disabled):

```bash
sudo /usr/local/sbin/sync-lite-admin check
sudo /usr/local/sbin/sync-lite-admin update
```

The first command only checks for a release. You can also run `update`
alone: it checks again, shows the version and archive SHA-256, and asks
before proceeding. To target this release explicitly, use
`sudo /usr/local/sbin/sync-lite-admin update v0.7`.

**Web UI** (if [enabled](#optional-chain-review)): open **About & Updates**
and select **Check for updates** → **Review update**. Verify the version
and checksum, then choose **Confirm update and restart** within ten minutes.
An open About page needs a refresh to show changes made from the CLI.

Both routes verify the signed manifest and package before stopping sync.
The worker checks a stopped-service backup, updates the server and helper,
then verifies the running build. Sign back in after restart or run:

```bash
sudo /usr/local/sbin/sync-lite-admin status
```

Check for matching installed and running versions, a successful job and a
new verified backup. Confirm any existing approval and [test sync](MANUAL_TESTING.md).

**About & Updates** after a successful update to 0.7. This server
uses the `testing` channel; the default is `stable`. Click to enlarge.

<a href="about-updates.png"><img src="about-updates.png" width="480" alt="About &amp; Updates showing version 0.7 installed and running, a verified backup and a successful restart."></a>

**Coming from an alpha?** Both channels offer stable 0.7. To stop receiving
prereleases, run `sudo /usr/local/sbin/sync-lite-admin channel stable`
before checking. Use `channel testing` to include future alphas. Switching
channels never downgrades the server. Explicit tags must match the channel.

**Interrupted update:** Check status, `systemctl status sync-lite` and the
reported backup path before retrying. Keep backups under
`/var/backups/sync-lite/` private; there is no automatic pruning. Never
use a backup marked `INCOMPLETE`. After correcting the cause,
`sudo /usr/local/sbin/sync-lite-admin recover` only reconciles an already
running, matching build. It never restores SQLite, retries an install or
guesses at a partial replacement. A mixed installation needs manual repair.

## Download A Release

These are **manual** downloads, not the managed installer. For signed setup
and future CLI or web updates use the [signed installer](#signed-installer)
instead. Do not replace individual files on a managed server.

Get the archive and `SHA256SUMS.downloads` from the
[GitHub release](https://github.com/luxzg/go-sync/releases/tag/v0.7).
The static archive needs no Go installation or external database service.

| Server | Archive suffix | Validation |
| --- | --- | --- |
| Linux x86-64 | `linux-amd64` | Preferred static build, native automated tests and packaged smoke |
| Linux x86-64 | `linux-amd64-cgo` | Optional mattn driver, native automated tests and packaged smoke. See bundled `RUNTIME.txt` for system library requirements |
| Linux ARM64 / ARMv7 | `linux-arm64` / `linux-arm` | Experimental static cross-builds |
| Linux x86 (32-bit), LoongArch64, POWER little-endian, RISC-V 64-bit, IBM Z | `linux-386`, `linux-loong64`, `linux-ppc64le`, `linux-riscv64`, `linux-s390x` | Experimental static cross-builds |

For an x86-64 static download, run this beside the downloaded files:

```bash
awk '$2 == "sync-lite-0.7-linux-amd64.tar.gz" { print; found=1 } END { if (!found) exit 1 }' SHA256SUMS.downloads > sync-lite.sha256 &&
  sha256sum --strict -c sync-lite.sha256 &&
  tar -xzf sync-lite-0.7-linux-amd64.tar.gz &&
  ./sync-lite-0.7-linux-amd64/sync-lite --version
```

Continue only after checksum verification succeeds. Release checksums detect
corruption; a checksum from the same release is not an independent signature.
The expected version is
`sync-lite 0.7` with Go `go1.27.5`. For another target, use its exact asset name.
On a Linux host with Bash and curl, you can also download and review the
[release staging script](https://github.com/luxzg/go-sync/releases/download/v0.7/stage-release.sh),
then run `bash stage-release.sh v0.7` as your ordinary user. It detects the
architecture, validates the selected archive, and prints the path to the
staged binary. Use that path in the [install](#deploy-on-debianubuntu-start-to-end)
or [backup-first update](#upgrade-to-07) steps.

## Documentation
- [Agent guidance](AGENTS.md): scope, accepted decisions, safety, and workflow.
- [Development setup](DEVELOPMENT_SETUP.md): clone, run, test, and build instructions.
- [Architecture and decisions](DEVELOPMENT_SETUP.md#architecture-and-decisions): request flow, storage ownership, and compatibility choices.
- [Two-device sync check](MANUAL_TESTING.md): verify browser results and inspect `brave://sync-internals/`.
- [Open work](TODO.md): prioritized follow-up work.
- [Completed and deferred work](FINISHED_TASKS.md): status and evidence archive.
- [Changelog](CHANGELOG.md): release and documentation history.
- [Maintenance record](MAINTENANCE.md): checked versions, upstream revision, and validation results.
- [Legacy token limits](LEGACY_TOKENS.md): historical omissions, the 0.4 safety decision, and future recovery requirements.
- [Audit remediation](AUDIT_REMEDIATION.md): dated finding-by-finding implementation and validation evidence.

## Upstream Reference
- Original project: https://github.com/brave/go-sync
- Upstream release reference: [`v0.1.21`](https://github.com/brave/go-sync/releases/tag/v0.1.21), released by `@johnhalbert` on **September 18, 2023**.

Upstream repository changes are reviewed separately from release tags. See the
[upstream-sync policy](AGENTS.md#syncing-the-fork-with-upstream).

## Version
- Stable version: [0.7](RELEASE_NOTES_0.7.md) (2026-12-17).
- See [field results](#validation-results-real-device-testing) for the tested upgrade paths.

Documentation updates do not change the binary version. Minor versions count upward as
integers, so `0.9` is followed by `0.10`.

Print the binary version and selected backend without opening a database:

```bash
./sync-lite --version
```

Version `0.4` addresses the audit's storage ordering, tag/accounting, protocol
validation, HTTP limits, shutdown, expiry, cache and test-safety findings. It adds
one small clock table without rewriting existing entities. Existing users should
keep the preferred default build and follow the [upgrade guide](#upgrade-to-07).
Both endpoint aliases, authentication, config and optional diagnostics remain.

## Choose A SQLite Build

Build from `go-sync/sync-lite/`. The module's source minimum is Go 1.26.0.
The release workflow pins Go 1.27.5 for deployment builds.

| Build | Selection | Validation |
| --- | --- | --- |
| **Preferred: modernc** | Default; no C compiler required | Tested on Linux x86-64, including automated sync, HTTP/HTTPS, restart, and upgrade checks |
| Optional: mattn/go-sqlite3 | `-tags sqlite_cgo`, CGO and a C compiler required | Same checks passed on Linux x86-64; MIPS compilation and router operation remain untested here |

For the preferred Linux x86-64 binary, with your chosen Go SDK on `PATH`:

```bash
./scripts/check.sh
./scripts/build.sh
./dist/sync-lite-linux-amd64 --version
```

The build helper disables CGO for the default build, producing a static binary
for Debian/Ubuntu deployment. The checks also exercise the optional backend and
therefore require a C compiler and ShellCheck on the **development machine**;
see [development prerequisites](DEVELOPMENT_SETUP.md#prerequisites). Building
only the preferred binary needs Go, without those test tools. The build helper
also writes SHA-256 and Go build-information files beside the binary.

`go build -o sync-lite .` still selects modernc. Use the helper above when you
want the documented static deployment artifact.

### Release Archives

From a clean, committed checkout, maintainers can build both Linux x86-64
backends and versioned binary/source archives with:

```bash
./scripts/release-artifacts.sh build
./scripts/release-artifacts.sh sign  # 0.7+ release maintainer only
./scripts/release-artifacts.sh verify
```

The fixed helper uses installed Go 1.27.5 under `~/sdk/` and writes only ignored
`dist/` outputs and owned temporary fixtures. It runs HTTP/HTTPS restart/signal
smoke checks against the exact archived binaries before publishing local outputs.
It does not deploy or publish a GitHub release. See
[artifact preparation](DEVELOPMENT_SETUP.md#release-artifact-preparation) for tools
and effects. The output set is:

- `dist/sync-lite-linux-amd64`: preferred static modernc binary.
- `dist/sync-lite-linux-amd64-cgo`: optional mattn binary, requiring compatible
  system libraries; inspect its `.runtime.txt` report before using it elsewhere.
- `dist/sync-lite-VERSION-linux-*.tar.gz`: binaries plus docs, sanitized service/
  env examples, source references, license notices and build/runtime information.
- `dist/go-sync-lite-VERSION-source.tar.gz`: the committed fork source, including
  reused parent packages; no Git history or untracked/ignored runtime files.
- `dist/SHA256SUMS` and `dist/release-manifest.json`: local integrity, source
  commit and artifact identity. `dist/SHA256SUMS.downloads` covers release
  downloads. Raw binaries have individual checksum/build reports.
- The signing step adds the public key, signed launcher and installer, and
  `dist/release.json` with its detached signature `dist/release.sig`. This
  signed manifest identifies the static Linux amd64 package for managed updates.

Use the preferred static binary for normal Debian/Ubuntu upgrades. From `dist/`,
`sha256sum -c SHA256SUMS` checks the complete output set. An archive is not an
installer: preserve existing config, certificates, SQLite files and backups;
follow the [upgrade guide](#upgrade-to-07). MIPS requires a compatible external
cross-compiler and is a source-build option.

### Experimental MIPS Build

The optional backend addresses the [reported modernc MIPS limitation](https://github.com/brave/go-sync/issues/393#issuecomment-6260138531).
It uses the same sync logic and SQLite schema. Driver selection happens when
compiling; it is not an environment setting for an existing binary.

For a native Linux x86-64 mattn build, use `./scripts/build.sh mattn`. For the
reporter's MIPS little-endian, soft-float target, this is an **untested example**
requiring an appropriate Zig installation:

```bash
CC="zig cc --target=mipsel-linux-musleabi -static" \
GOOS=linux GOARCH=mipsle GOMIPS=softfloat \
./scripts/build.sh mattn
```

Expected output: `dist/sync-lite-linux-mipsle-cgo`. The helper enables CGO and
adds `-tags sqlite_cgo`. A direct custom build must include both settings;
`-tags sqlite_cgo` with CGO disabled intentionally fails at compile time.
Static linking depends on the selected C toolchain and target; check the result
before deployment. A compiler is needed on the build machine, not the router.

Please report whether the build and actual sync work, along with the router
manufacturer/model, CPU architecture, OS/distribution, firmware version, Go/Zig
versions, and exact build command. Include sanitized errors and `--version`
output. Keep sync codes, tokens, certificates, databases, and private hostnames
out of public reports. MIPS/ARM remain community-test targets, not supported
deployment claims.

## What it keeps
- Brave sync protobuf API behavior via `ClientToServerMessage` and `ClientToServerResponse`
- Auth token validation compatible with Brave's existing server logic
- Commit/GetUpdates/ClearServerData flow from Brave `go-sync` command logic

## Runtime Simplifications
- External DynamoDB service requirement, replaced by SQLite
- External Redis service requirement, replaced by an in-memory adapter
- Prometheus/metrics
- Health-check endpoints

Version 0.4 serializes complete authenticated commands, including
quota/cache bookkeeping. This favors correctness and simplicity for a few
devices over throughput. Run **one sync-lite process per database**, not a
multi-worker deployment. Uploads and response writes stay outside that gate.
Quotas remain approximate; existing version-2 counters are not
silently replaced by live-row recounts.

The inherited soft quotas are normally 50,000 combined items and 30,000 History
items, with a bounded allowance for legacy over-limit History counts. At the
History-only cap, upstream may acknowledge additional History items with
`SUCCESS` without storing them; other types can continue below the combined
cap. An overall successful commit is therefore not always proof of persistence.
Initial roots are outside normal commit counting, and History quota buckets
age separately from row expiry. These behaviors are covered by synthetic tests,
not changed or silently recounted in 0.4. The pre-existing positive version-1
count migration remains separate; it can recalculate counts, not entity payloads.

The build still reuses packages from the parent `go-sync` checkout. This retains
inherited AWS, Redis, and Prometheus module dependencies to keep changes small;
their presence does not mean those services need to run. SQLite is the added
storage dependency. Building from source requires
both the parent sources and `sync-lite/`; a plain upstream clone does not contain
these additions. A compatible prebuilt binary does not require Go on the server.

## Endpoints
- `POST /command/` (primary endpoint)
- `POST /v2/command/` (compatibility alias)

Authenticated requests are limited to 10 MiB on the
wire and after decompression; oversized bodies return HTTP 413 before command
dispatch. Gzip is read to completion so malformed streams are rejected. The
standalone server bounds header reads to 10 seconds and body reads, response
writes and idle connections to two minutes. These are connection deadlines,
not an atomic rollback or proof that background command work was cancelled.

Both routes share 32 request slots, eight for simultaneous buffering. An
overloaded server returns HTTP 503 with a retry hint. The server rejects
malformed commands, more than 4,096 commit entries or more than 512 progress
markers. Large downloads can take extra polls: the 500-entry limit also has
a soft 10 MiB data budget, with exceptions for progress, the initial Nigori
record and pre-existing equal timestamps. This is not a process memory cap.

`/command/` originally worked around Brave stripping `/v2/` from the server URL.
That client bug has been fixed upstream; both endpoints remain supported.

## Configuration
- `LISTEN_ADDR` default `:8295`
- `SQLITE_PATH` default `./sync-lite.db`
- `TLS_CERT_FILE` optional path to certificate file (enable HTTPS when set with key)
- `TLS_KEY_FILE` optional path to private key file (enable HTTPS when set with cert)
- `BLOCKED_CLIENT_IDS` optional comma-separated list
- `HIGH_DEVICE_LIMIT_CLIENT_IDS` optional comma-separated list
- `SYNC_LOG_CONFLICTS` optional: exactly `1` enables rate-limited conflict reason/type logs; unset or other values leave it disabled
- `ADMIN_UI=1` enables the optional [LAN admin page](#optional-chain-review).
- `ADMIN_WEB_UPDATES=1` permits manual web updates on a managed installation.
  Requires the admin page. Both settings default to off for new installs.

Conflict diagnostics do not include item/chain IDs, URLs, names, keys, or
payloads. See [diagnosing commit conflicts](MANUAL_TESTING.md#diagnosing-persistent-commit-conflicts).
`:memory:` is supported only as disposable development state: one retained
private connection per store, no disk persistence and no restart recovery.

## First Run and SQLite Schema
`sync-lite` creates/opens the SQLite DB file on startup and automatically creates required schema if missing.
- DB init path: `NewSQLiteStore(...)` in `sync-lite/sqlite_store.go`
- Schema bootstrap: `initSchema(...)` in `sync-lite/sqlite_store.go`
- WAL checkpoint behavior:
  - Startup runs `PRAGMA wal_checkpoint(TRUNCATE)` once.
  - Graceful shutdown (`SIGINT`/`SIGTERM`, including `Ctrl+C`) runs `PRAGMA wal_checkpoint(TRUNCATE)` again before DB close.
  - A busy checkpoint is reported as an error; journal files must never be deleted manually.
- Both drivers use synchronous=FULL and a 5000 ms busy timeout on each connection.

In 0.4, shutdown stops admission, gives requests ten seconds
to drain, then closes connections and waits up to five more seconds. SQLite is
checkpointed/closed only after tracked handlers finish. Datastore calls remain
bound to the HTTP request context even where upstream uses a background context.
Forced, failed or incomplete cleanup returns a nonzero exit status, not a
"stopped cleanly" message. If handlers remain stuck, database cleanup is skipped
and normal SQLite WAL recovery is left for the next open. Do not delete journals.
TLS configuration/files are validated before opening the database.
ClearServerData commits its disabled marker and data removal atomically; a
cancelled request cannot leave just the marker committed with data stranded.
General multi-entry commits retain upstream's per-entry outcomes, not atomic-batch
semantics.

### 0.4 Storage Compatibility

Version 0.4 automatically adds the small `sync_clocks` table. It does not
rewrite existing entities, tokens, counts, tags or encrypted payloads. Subsequent
entity writes allocate strictly increasing per-chain/type timestamps under
SQLite's writer lock, so commit order and scalar progress tokens agree even
within one millisecond. Clock state commits with the entity and survives restart
and future expiry cleanup. Creation times and server-root version conventions stay.

Existing configuration and database files remain usable. Follow the backup-first
binary update procedure below. No export/import or client reset is required. Automated checks
include actual 0.2, 0.3 and 0.3.1 fixtures through both backends and old-version
reopen. Older binaries ignore the new table but reintroduce the old ordering bug;
binary rollback is not a database restore or an automatic recovery procedure.

This prevents new timestamp ties and late-commit omissions. It does not repair
already-issued old tokens or replay previously skipped records, and old tied
cohorts can still straddle a page. Existing records are deliberately not
retimestamped. Do not reset a valuable chain as an upgrade step.
The [legacy-token strategy](LEGACY_TOKENS.md) explains the tested limitations and
why recovery is a separate opt-in design, not an automatic upgrade migration.

0.4 also restores physical retirement for History and History-delete-directive
rows whose explicit expiry is in the past (normally 14 days). Cleanup is lazy,
chain-scoped and bounded to 256 rows per pass during relevant reads/writes;
non-expiring records and normal tombstones are not purged. There is no startup
bulk deletion, background service or counter recount. A recommitted expired
History item can be inserted again with its normal new expiry instead of being
acknowledged but remaining invisible. Existing unexpired items keep their expiry.
When no expired work exists, the cleanup probe is read-only. Clock state is
preserved before deleting legacy rows, including the last record of a type.
Binary rollback cannot undo normal expiration; keep the documented backup.

## Brave Setup Notes
### 1) Custom sync URL support (closed/resolved)
Brave has support for overriding sync server URL, including Android workflows. See:
- https://github.com/brave/brave-browser/issues/43181 (Closed)

### 2) `/v2` stripping bug (fixed upstream)
Brave issue [#48909](https://github.com/brave/brave-browser/issues/48909) is closed.
The [client fix](https://github.com/brave/brave-core/pull/37237) preserving the URL
path merged on June 18, 2026. Availability depends on the installed Brave version.

No sync-lite configuration change is needed: keep the base URL shown below.
Both `/command/` and `/v2/command/` remain accepted for compatibility.

## Run
First [clone the fork and prepare the module](DEVELOPMENT_SETUP.md#clone-run-test-and-build).
From the fork's root directory:

```bash
cd sync-lite
go mod tidy
export LISTEN_ADDR=127.0.0.1:8295
go run .
```

### Run with HTTPS (Let's Encrypt)
Set both TLS vars and start the service:

```bash
export LISTEN_ADDR=":8295"
export TLS_CERT_FILE="/etc/letsencrypt/live/your-domain/fullchain.pem"
export TLS_KEY_FILE="/etc/letsencrypt/live/your-domain/privkey.pem"
go run .
```

If `TLS_CERT_FILE` and `TLS_KEY_FILE` are both set, `sync-lite` serves HTTPS directly via `ListenAndServeTLS`.

### Better than repeated `export`: use an env file
Use one env file and load it automatically instead of exporting every shell session.

Recommended files included in this repo:
- Env template: `sync-lite/deploy/sync-lite.env.example`
- systemd unit template: `sync-lite/deploy/sync-lite.service.example`
- Optional local helper script: `sync-lite/scripts/run-with-env.sh`

#### Option A (recommended): systemd + EnvironmentFile
Follow [Deploy on Debian/Ubuntu](#deploy-on-debianubuntu-start-to-end) below for
the complete user, binary, configuration, certificate, and service setup.
Runtime settings persist in `/etc/sync-lite/sync-lite.env`.

#### Option B: local script for non-systemd runs
From the fork's root directory (do not overwrite an existing `.env`):

```bash
cd sync-lite
cp deploy/sync-lite.env.example .env
$EDITOR .env
./scripts/run-with-env.sh ./.env
```

Then point Brave to:

```text
https://go-sync-lite.your-domain.com:8295/
```

Use `http://localhost:8295/` instead for local HTTP testing. Brave's setting takes
the base URL; `/command/` is the request endpoint used for direct smoke tests.

## Deploy on Debian/Ubuntu (Start to End)

**Recommended:** use the [signed installer](#signed-installer) for a
standard Debian/Ubuntu x86-64 systemd host. It creates the service account,
directories, configuration and units. Do **not** repeat the manual steps
below after using the wizard. Continue with [Brave setup](#7-configure-brave-sync-url).

**Manual installation only:** The following steps are for a fresh, unmanaged
installation. They do not install the signed update service. If you already
run sync-lite, see [Upgrade to 0.7](#upgrade-to-07) instead.

Start by [downloading and verifying a compatible archive](#download-a-release).
If building from source, follow
[clone, run, test, and build](DEVELOPMENT_SETUP.md#clone-run-test-and-build).
Go is needed only on the build machine. The systemd unit runs the compiled
binary below.

### 1) Prepare DNS/network/certificate
1. Get a domain and point it to your server.
2. No port forwarding is needed for LAN use. Only forward the sync port if
   you intend to provide remote access. Never forward the admin port.
3. Obtain a matching certificate, for example with Let's Encrypt.

Allow inbound TCP `8295` in the server firewall for HTTPS. Keep plain HTTP testing
local and do not expose it publicly. `:8295` listens on available interfaces, not
only localhost; restrict access during the HTTP test.

### 2) Download or copy `sync-lite` binary
From the extracted archive on the server, install the verified binary. Adjust
the path if you used the staging script or copied a verified local build.

```bash
sudo install -m 0755 ./sync-lite-0.7-linux-amd64/sync-lite /usr/local/bin/sync-lite
```

### 3) Create service user and directories
```bash
sudo useradd --system --user-group --home-dir /var/lib/sync-lite --no-create-home --shell /usr/sbin/nologin sync-lite
sudo install -d -o root -g root -m 0700 /etc/sync-lite
sudo install -d -o sync-lite -g sync-lite -m 0700 /var/lib/sync-lite
```
Note: Make sure your new user `sync-lite` can access and read certificate and key files!

These directory commands are for a fresh installation. When upgrading, review
existing ownership/modes instead of recursively changing them; intentional
group-readable backup/certificate setups may need their existing access retained.
New database files are created owner-only (0600), without chmodding existing
files. The service umask below keeps newly created artifacts private. Database
metadata, journals and backups are private even when payloads are encrypted.

### 4) Create env config (HTTP test or HTTPS production)
On a **fresh install**, create a root-only file in the private directory above.
For an existing installation, edit the existing file instead.
```bash
sudo touch /etc/sync-lite/sync-lite.env
sudo chmod 0600 /etc/sync-lite/sync-lite.env
sudo nano /etc/sync-lite/sync-lite.env
```
And you can start with example template:
```dotenv
# sync-lite runtime environment
# Copy to /etc/sync-lite/sync-lite.env (or another secure path)

LISTEN_ADDR=:8295
SQLITE_PATH=/var/lib/sync-lite/sync-lite.db

# Enable HTTPS by setting both values
# Make sure user that is used to run the binary can access these files!
TLS_CERT_FILE=/var/lib/sync-lite/fullchain.cer
TLS_KEY_FILE=/var/lib/sync-lite/private.key

# Optional comma-separated client-ID policy lists (not a chain admission allowlist)
BLOCKED_CLIENT_IDS=
HIGH_DEVICE_LIMIT_CLIENT_IDS=
```

Set one of these modes:

Mode A: HTTP local testing on `8295`
```dotenv
LISTEN_ADDR=127.0.0.1:8295
SQLITE_PATH=/var/lib/sync-lite/sync-lite.db
TLS_CERT_FILE=
TLS_KEY_FILE=
```
Test URL example:
```text
http://localhost:8295/
```

Mode B: HTTPS on `8295`
```dotenv
LISTEN_ADDR=:8295
SQLITE_PATH=/var/lib/sync-lite/sync-lite.db
TLS_CERT_FILE=/var/lib/sync-lite/fullchain.cer
TLS_KEY_FILE=/var/lib/sync-lite/private.key
```
Example HTTPS URL:
```text
https://go-sync-lite.your-domain.com:8295/
```

### 5) Install and start systemd service
```bash
sudo nano /etc/systemd/system/sync-lite.service
```

Populate with this example service unit:
```ini
[Unit]
Description=sync-lite Brave Sync server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=sync-lite
Group=sync-lite
UMask=0077
WorkingDirectory=/var/lib/sync-lite
EnvironmentFile=/etc/sync-lite/sync-lite.env
ExecStart=/usr/local/bin/sync-lite
Restart=on-failure
RestartSec=3s

# Optional hardening
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
ReadWritePaths=/var/lib/sync-lite

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sync-lite
sudo systemctl status sync-lite
```

### 6) Verify logs and connectivity
```bash
journalctl -u sync-lite -n 200 --no-pager
```

Quick endpoint smoke test:
```bash
curl -i http://localhost:8295/command/
```
Expected without token: `401 Unauthorized` (server reachable).

This smoke test applies to HTTP mode. In HTTPS mode, use your certificate's
hostname with HTTPS on the same port and the `/command/` endpoint. A 401 verifies
reachability and the unauthenticated response, not complete sync behavior.

### 7) Configure Brave sync URL
Use:
```text
http://localhost:8295/
```
for local HTTP testing, or:
```text
https://go-sync-lite.your-domain.com:8295/
```
for remote HTTPS deployment.

Notes:
1. Brave is configured with the base URL shown above. The server accepts `/command/` and the `/v2/command/` compatibility alias as request endpoints.
2. The documented native TLS setup requires a service restart to load renewed certificate files. The accepted operator workaround copies the renewed full chain and private key into `/var/lib/sync-lite/`, makes them readable by `sync-lite` with restricted permissions, and restarts the service. Use the exact filenames configured in the env file. Renewal and copy scheduling are external to this project; no ACME automation was added to sync-lite.

After setup, follow the [two-device sync checklist](MANUAL_TESTING.md) to verify
fresh items travel in both directions, not just that devices appear in the chain.

## Upgrading Safely
Existing SQLite data is valuable. The initial release needed no DynamoDB
migration, but that does not make later SQLite upgrades safe without checks.

1. Keep the working binary and obtain a consistent database backup before an
   update. Stop all writers before copying database files, or use a supported
   SQLite snapshot procedure. Include any required WAL state; never delete WAL
   files manually or assume a live copy of the main `.db` file is sufficient.
2. Before deploying a binary, dependency, or SQLite change, validate data/schema
   preservation, read/write behavior, integrity, and restart recovery against
   representative synthetic prior-version databases. Check whether migration is
   needed and document it explicitly before upgrading real data.
3. Preserve the existing env file, certificates, database ownership, and backups.
   Verify the deployed artifact and service after the planned restart, then
   confirm client synchronization.
4. Check old-binary compatibility before rollback. Replacing a binary is not a
   database restore; restoration must be an explicit operator decision, never
   automatic update or test cleanup.

The managed updater checks a private copy of the stopped database and WAL
before replacement. It retains the previous binary, configuration, state
and any previous admin helper. Keep independent copies of external TLS
files and the systemd configuration. A database backup alone is not a
complete managed installation.

**Extra precaution for 0.5, 0.6 or 0.6.1:** The signed installer already
creates and verifies a backup. For a second, independent copy, use just
step 3 of the [manual procedure](#manual-binary-upgrade).
After it succeeds, restart the original service with
`sudo systemctl start sync-lite` and confirm `sudo systemctl is-active sync-lite`
reports `active`. Return to the [signed installer](#first-install-or-adoption);
do not replace the binary in step 4.

<a id="upgrade-from-02-to-03"></a>
<a id="upgrade-from-02-or-03-to-031"></a>
<a id="upgrade-to-04"></a>
<a id="upgrade-to-05"></a>
<a id="upgrade-to-06"></a>
<a id="upgrade-to-061"></a>

### Upgrade To 0.7

- **Standard 0.5, 0.6 or 0.6.1:** use [first install or adoption](#first-install-or-adoption) once, even if you have the old `sync-lite-admin` script.
- **Managed 0.7 alpha:** use [later updates](#later-updates), not the installer or a binary swap.
- **Unmanaged custom or older deployments:** review the [manual steps](#manual-binary-upgrade) below.

**Keep your existing sync chain, SQLite database, env file, certificate paths,
systemd unit, and any existing approval decisions. No database export/import,
client reset, or reapproval is needed.** Use the preferred modernc build for
existing servers.
Review the [storage/expiry changes and limitations](#04-storage-compatibility)
first. Do not replace your configuration or certificate files with examples.
The 0.7 approval switch is stored in SQLite when initialized. Keep existing
legacy review settings during adoption. Check the policy and existing decisions
after restart. No schema migration is required from alpha.4. Earlier upgrades
may add the review settings, decision generation and clock tables or columns
as needed. See [chain review](#optional-chain-review).

Automated checks use archived stable and alpha source to create synthetic
databases, independently upgrade clean/committed-WAL fixtures through each
current driver, and reopen/read/write with the old version. They compare original
schema and records (including exact BLOB/NULL values), exercise datastore
write/readback, integrity and cross-driver reopen. For a manual binary
replacement, you must make the backup yourself.

#### Manual Binary Upgrade

**Unmanaged installations only.** Adapt these paths to your layout before
running anything. Do not mix this procedure with the signed updater.

1. [Download and verify the release](#download-a-release), or build it on the
   development machine with the pinned SDK and transfer it to the server:

```bash
./scripts/validate-remediation.sh build
scp dist/sync-lite-linux-amd64 user@server:~/sync-lite-0.7
```

2. On the server, check the candidate before stopping the service:

```bash
chmod +x ~/sync-lite-0.7
~/sync-lite-0.7 --version
```

Expected for the preferred build: `sync-lite 0.7`, backend `modernc`, target
`linux/amd64`, Go `go1.27.5`. Substitute your verified download path if used.

3. Pause scheduled restarts, certificate jobs and other writers. Stop the
   service and make a private backup. Run this as one block under Bash.
   If any step fails or the service restarts, **do not proceed**.

```bash
(
  set -eu
  stopped() {
    test "$(sudo systemctl show sync-lite -p ActiveState --value)" = inactive
    test "$(sudo systemctl show sync-lite -p MainPID --value)" = 0
  }
  sudo systemctl stop sync-lite
  stopped
  sudo install -d -o root -g root -m 0700 /var/backups/sync-lite
  backup_dir="$(sudo mktemp -d /var/backups/sync-lite/pre-0.7.XXXXXXXX)"
  test -n "$backup_dir"
  sudo touch "$backup_dir/INCOMPLETE"
  sudo cp -a /var/lib/sync-lite "$backup_dir/state"
  sudo cp -a /etc/sync-lite "$backup_dir/config"
  sudo cp -a /usr/local/bin/sync-lite "$backup_dir/sync-lite-previous"
  sudo sync -f "$backup_dir"
  sudo diff -qr --no-dereference /var/lib/sync-lite "$backup_dir/state"
  sudo diff -qr --no-dereference /etc/sync-lite "$backup_dir/config"
  sudo cmp /usr/local/bin/sync-lite "$backup_dir/sync-lite-previous"
  stopped
  sudo unlink "$backup_dir/INCOMPLETE"
  echo "Backup complete: $backup_dir"
)
```

Confirm the backup completed successfully before continuing. Keep any `.db-wal`
and `.db-shm` files with the stopped database. The state/config backup may contain
private keys; keep it private. Never run both versions against the database at
the same time.

4. Replace only the binary and start the existing unit:

```bash
test "$(sudo systemctl show sync-lite -p ActiveState --value)" = inactive &&
  test "$(sudo systemctl show sync-lite -p MainPID --value)" = 0 &&
  sudo install -m 0755 ~/sync-lite-0.7 /usr/local/bin/sync-lite &&
  /usr/local/bin/sync-lite --version &&
  sudo systemctl start sync-lite
sudo systemctl status sync-lite
journalctl -u sync-lite -n 50 --no-pager
```

5. Confirm the startup log reports `0.7` and verify that your existing Brave
   clients resume synchronization using the [two-device checklist](MANUAL_TESTING.md).
   Their server URL stays the same. Resume paused maintenance jobs.

If an update fails, stop the service before further action. The test matrix
verified reopening synthetic databases with older releases. Rolling back to
0.6.x reverts to environment-based approval; check that setting first.
Versions 0.5 and earlier do not enforce approvals.
Binary-only rollback also restores the previous binary's embedded Go runtime
and cannot undo normal TTL expiration. Keep the backup and ask for help if your
database or configuration differs; do not restore or replace user data
automatically. This procedure is for the documented systemd layout; adjust paths
only if your installation deliberately uses another layout.

## Public Hosting
With review off, any authenticated Brave chain that can reach the sync
listener can use it. Use network restrictions if access should be limited.
The [optional chain review](#optional-chain-review) checks **whole chains**:
anyone with an approved chain's sync code can still join that chain.

## Optional Chain Review

The LAN admin page, web updates and chain approval are separate choices.
You can use the page for updates without requiring chain approval. On a
new installation, access is open to authenticated chains until you select
**Enable approval**. Keep the sync port restricted during enrollment.

**Already configured by the wizard?** Open the admin address you chose,
sign in as **admin** and go to step 5. On an existing managed server with
the UI enabled, you can opt into updates by setting `ADMIN_WEB_UPDATES=1`
once in `/etc/sync-lite/sync-lite.env` and restarting sync-lite.

**Upgrading from 0.6.x?** Keep existing settings. If `ADMIN_UI` is absent,
`CHAIN_REVIEW=1` enables the listener and seeds approval on first use.
Once saved, the SQLite policy takes precedence. Turning off the listener
does not disable approval. Never roll back without checking the older
binary's environment-based policy.

<a href="chain-review-admin.png"><img src="chain-review-admin.png" width="480" alt="sync-lite Chain review page with pending, approved, and revoked sections. Both usernames are redacted."></a>

Select the image to see the full-size view.

1. Keep both ports on your trusted LAN during setup. The admin port must stay
   private: do not port-forward or proxy it. Choose a separate port, such as
   `8296`, and the server's private IPv4 address. The admin listener reuses
   the sync certificate and key. Prefer a dedicated admin hostname covered by
   that certificate, resolving privately. Cookies are scoped to a hostname,
   not a port. Do not share that hostname with unrelated web applications.
2. Choose a unique random password of at least 20 characters. Generate its
   hash privately on the server:

```bash
systemd-ask-password 'New sync-lite admin password:' | /usr/local/bin/sync-lite --hash-admin-password
```

3. Set these values once in the existing `/etc/sync-lite/sync-lite.env`, using
   your LAN IP, certificate hostname (no scheme or port), and the complete
   printed hash. Keep the environment file private. Leave the existing sync
   URL, TLS paths, and database path unchanged. Only set web updates to
   `1` if you used the signed installer and want that option.

```ini
ADMIN_UI=1
ADMIN_WEB_UPDATES=0
CHAIN_ADMIN_ADDR=192.168.1.10:8296
CHAIN_ADMIN_HOST=review.your-domain.com
CHAIN_ADMIN_PASSWORD_HASH='paste-the-complete-generated-hash-here'
```

4. Before restarting, restrict the sync port so only a known device can be
   allowed through during enrollment. Restart with
   `sudo systemctl restart sync-lite`, then open
   `https://review.your-domain.com:8296/` from the LAN. Sign in as
   **admin** with the original password, not the hash. Do not bypass
   certificate warnings.
5. In **Chain review**, select **Enable approval** if you want to require
   it and it is not already enabled. Existing saved decisions are retained.
   For an unapproved chain, let a known device reach the sync port and wait
   for its next sync attempt.
   Compare both ends of the pending row's shortened Username against
   **About → Identity → Username** in `brave://sync-internals/` on that
   device. Ignore spaces and `@brave.com`. Approve only a match you can
   verify. Never share sync words, QR codes, tokens, or full diagnostics.
   After approval, restore normal trusted-LAN access to the sync port.

Pending requests age out after 48 hours; a later authenticated retry can
appear as a new pending request. **Last seen** records an approved request
reaching the server, not successful delivery of a sync item. The revocation
filter changes which rows are visible, not which chains are blocked.
Use **All dates** to see older revocations. Revoked chains still occupy
capacity. If a form is stale, reload and verify the current state before
deciding again. Revocation blocks future admissions, not requests already
admitted. No sync data is deleted when changing a review decision.

**Disable approval** allows all authenticated chains that can reach the
sync port, including pending and revoked ones. Saved decisions are retained.
Keep network restrictions in place.

## Testing
For a hands-on browser check after installation or an upgrade, use
[Verify Sync Between Two Brave Devices](MANUAL_TESTING.md). It covers unique
bookmarks, remote edits, tabs/groups, diagnostic views, and safe troubleshooting.
The October `0.3.1` check confirmed desktop-to-phone bookmark delivery, the
phone's bookmark edit returning to desktop, and fresh tab groups arriving in
both directions. Fresh tabs and history also arrived in both directions.
These checks do not establish complete coverage of every category or client.
Do not reset the chain to test synchronization.

### Automated Tests
From the fork's root directory:

```bash
cd sync-lite
GOWORK=off go test ./...
```

Run this from `sync-lite/`. `GOWORK=off` disables workspace mode; the working
directory and `./...` select this module's packages. It does not prevent their
upstream imports from compiling, and does not select sync-lite when run elsewhere.

The user reported the integration suite passing. Its documented cases cover:
- Unauthorized `/command/` request handling
- Commit + GetUpdates roundtrip
- Disabled-chain response (`DISABLED_BY_ADMIN`)
- Gzip request body handling
- Multi-client isolation (no cross-chain data leakage)
- Same client-side entity ID in different chains (no cross-chain conflict)

The local remediation follow-ups also cover nested batch parent-ID mapping,
AI Chat conversation/entry creation, remote updates, stale conflicts, tombstones
and reopen, including opaque payloads and unknown specifics fields. Quota tests
cover initialization/root offsets, batch boundaries, legacy boosts, History
acknowledgement at its cap, bucket rotation and legacy/future count versions.
These are synthetic server protocol checks, not AI Chat or quota-limit browser
field results. The focused repeatable command is:

```bash
./scripts/validate-remediation.sh followups
```

It also characterizes historical token omissions; passing those tests does not
mean old skipped updates have been recovered. No production code changed during
the local follow-up pass, so version 0.4 is unchanged.

The repeatable checks are:

```bash
./scripts/check.sh
./scripts/test-upgrade.sh
./scripts/smoke-test.sh
./scripts/security-check.sh
```

Run from `sync-lite/`; prerequisites and tool overrides are documented in
[development setup](DEVELOPMENT_SETUP.md#validation-commands). The upgrade helper
needs the full fork history, including the `0.2` baseline commit. All runtime
fixtures and server processes are isolated; these checks never use your live
database or installed service. The [maintenance record](MAINTENANCE.md) describes
the checked scope and remaining limits.

## Validation Results (Real Device Testing)
### December 2026: Version 0.7-alpha.4
The operator updated from alpha.3 via CLI. Backup verification and restart
succeeded. After refreshing About and signing in again, the operator confirmed
alpha.4, the existing approval, and two-way tabs and history on desktop and
Android. These are prerelease results, not a full retest of stable 0.7.

### December 2026: Version 0.7-alpha.3
The operator updated from alpha.2 through **About & Updates**. After
signing back in, the page showed a verified backup and matching installed
and running versions. The service and admin login remained available
after overnight suspend and resume. This checks the update path, not
every sync category.

### December 2026: Version 0.7-alpha.2
The operator upgraded directly from 0.6.1 using the signed launcher and
confirmed the existing approval, tab sync and manual testing-channel check.
This was not a full retest of all data types or a web-triggered update.

### December 2026: Version 0.6.1
The operator upgraded from 0.6 with the backup-first helper. A new tab on
each device appeared in the other device's history with LAN review enabled
and the existing chain still approved. This was not a full category retest.

### December 2026: Version 0.6

On **2026-12-07**, the operator updated from 0.5 to alpha.2 with the backup-first
helper, approved the existing chain, and confirmed history sync between
desktop and Android. The operator then approved the alpha.3 admin UI for stable
release and later reported installing stable 0.6. This is not a full retest
of all sync categories.

### December 2026: Version 0.5

On **2026-12-05**, the operator confirmed `0.5` running after a backup-first
update from `0.3.1`. Tabs appeared in history on both mobile and desktop Brave.
Other sync categories were not checked in this pass. On the existing server,
the operator helper confirmed `update v0.5` made no changes, and `install`
refused to overwrite the installed service. A fresh install using the helper
remains unverified in the field.

### October 2026: Version 0.3.1

On **2026-10-19**, the operator confirmed `0.3.1`/modernc over HTTPS between the
Debian desktop and Android phone. A desktop-created bookmark reached the phone;
an edit on the phone subsequently reached desktop. Fresh test tab groups from
each device also reached the other. Exact delays were not measured.

The phone was Brave Nightly **1.100.5**, Chromium **156.0.8078.39**, 64-bit,
on Android **16**. The desktop's exact browser version was not recorded.
The operator subsequently confirmed fresh open tabs and history arrived in both
directions too, after delays of several minutes. These are operator-reported
device checks, not an exhaustive protocol validation. Other categories were not
freshly retested in this report.

### Earlier Coverage

The user reported additional real-world validation with two Brave clients using the same sync-server override URL:
- Debian Linux Brave (Flatpak)
- Android Brave Nightly (APK)

Two-way sync was tested in both directions between these devices with sync categories enabled.

Confirmed working in testing:
- Passwords (including 1000+ imported entries and manual inserts)
- Bookmarks and bookmark folders
- Autofill address profiles
- General autofill form data
- Sessions
- Open tabs
- Tab groups
- History
- Preferences (partial; more same-platform testing may improve coverage confidence)

User observations also included:
- Encrypted sync payloads visible in SQLite (not a claim of whole-database or metadata encryption)
- `brave://sync-internals/` shows Nigori keys
- `brave://sync-internals/` data is consistent across both tested devices

These observations support the tested setup; they are not a cryptographic audit
or proof of compatibility with every client version or corner case.

### Longer-Term Use
On 2026-05-26 the user reported that syncing between desktops and a phone was
still working well after a couple of months of use.

On **2026-09-13**, syncing was again confirmed working between updated Debian
Brave (Flatpak) and Android Brave Nightly (APK), including passwords, bookmarks,
tabs, and tab groups. Testing included extended service downtime, service
restarts, and server reboots/restarts. Sync resumes once the service is available
and both clients have network access to it.

These are user-reported field results for version `0.2`, not automated recovery
tests or a guarantee for every platform and browser version.
