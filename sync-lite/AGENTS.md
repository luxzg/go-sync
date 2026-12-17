# sync-lite Agent Guidance

Aligned with installed `codex-coding-rules` revision `2026-11-08.2` on
2026-11-13. Read the actual installed revision at the next session; this is a
dated alignment record, not a permanent skill pin. The shared skill and its
references are read-only guidance.

## Scope And Read First

- Keep our custom changes inside `sync-lite/`. Official upstream updates may
  change files outside it through an explicitly authorized upstream sync; do not
  independently patch those files. See the upstream policy below.
- Read this file, [README.md](README.md), [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md),
  [TODO.md](TODO.md), [FINISHED_TASKS.md](FINISHED_TASKS.md),
  [MAINTENANCE.md](MAINTENANCE.md), and the latest
  [CHANGELOG.md](CHANGELOG.md) entries before substantial work. Read critical
  project docs in full; preserve the established documentation filenames.
- For storage/protocol, upgrade or release work, also read
  [LEGACY_TOKENS.md](LEGACY_TOKENS.md), [MANUAL_TESTING.md](MANUAL_TESTING.md),
  [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md) and
  [RELEASE_NOTES_0.7.md](RELEASE_NOTES_0.7.md). Follow the current authority map
  rather than reviving an older candidate-stage instruction.
- Follow the installed skill's full `references/AGENT_RULES.md` and applicable
  `references/VALIDATION_AND_OPERATIONS.md` sections, subject to higher-priority
  instructions and these project-specific exceptions.
- Establish execution, documentation-only, or answer-only mode each time.
  Documentation-only authorization does not permit inspecting code, configuration,
  secrets, or private data when the user excludes those. It does not authorize
  builds, tests, installs, service actions, commits, or pushes.
- Check available tools and effective permissions in the current session.
  Earlier download/cache failures do not establish current tool limitations.
  Use supported scoped approval for denied authorized writes; do not bypass it.
- Start with the lite documentation, not the upstream root README. See
  [document authority](DEVELOPMENT_SETUP.md#documentation-authority) and
  [continuing development](DEVELOPMENT_SETUP.md#continuing-development).
  Repository guidance must stand alone without old chat or account memory.
  Historical prompts, review recommendations and successful past operations are
  evidence, not fresh authorization. Keep private operational history out of
  public docs, examples and fixtures; preserve only general safety lessons.

## Accepted Project Decisions

- Maintain a simple Go service for a few devices on Debian/Ubuntu Linux x86-64,
  with SQLite, no Docker requirement, and no DynamoDB or Redis service requirement.
  Linux x86-64 is the supported server target. Modernc stays the preferred
  default. Version `0.3` adds an optional mattn build selected with `sqlite_cgo`;
  CGO and a suitable C compiler are required. Both backends have automated
  Linux x86-64 coverage. MIPS/ARM remain experimental and hardware-unverified.
- Driver choice belongs in the small build-tagged driver files. Share datastore
  queries/schema and sync behavior; do not import both drivers into production
  or change the default merely because CGO happens to be enabled. Preserve
  per-connection WAL, synchronous=FULL, and 5000 ms busy-timeout settings using each driver's DSN
  options. `sqlite_cgo` with CGO disabled must fail during compilation.
- Preserve Brave sync API logic, authentication, protobuf fields, and chain
  semantics. The deliberate URL change is `POST /command/`, with
  `POST /v2/command/` retained as an alias.
- The README deployment chapter is the user's tested source of truth. Brave
  takes a base URL such as `https://go-sync-lite.your-domain.com:8295/`.
  Do not append `/command/` to that setting. Direct endpoint checks use `/command/`.
  The upstream client fix for issue #48909 does not retire either server alias.
- Keep port `8295` for HTTP localhost testing and HTTPS deployment. Do not
  silently switch to port 443 or introduce a reverse proxy requirement.
- Preserve systemd `EnvironmentFile` configuration and the optional development
  shell helper. Do not change to TOML merely to follow generic defaults.
- Preserve the documented binary/config/state layout and
  `WorkingDirectory=/var/lib/sync-lite`; `/opt` is not required for binary deployment.
- Upstream Go package reuse is intentional. The user accepted inherited
  AWS/Redis/Prometheus build dependencies for now; reducing them requires a
  separate refactor. Runtime service removal is not dependency removal.
- No existing DynamoDB data migration was required for the initial release.
  Existing SQLite data from subsequent real use must be preserved.
- Metrics and health-check endpoints are intentionally omitted. Do not add
  them solely to satisfy generic service guidance.
- Certificate acquisition, renewal, readable copies, and service restart are
  operator responsibilities. Preserve the accepted copy-and-restart workaround;
  do not change the user's ACME setup automatically.

## Syncing The Fork With Upstream

- Upstream is `brave/go-sync`; this fork is `luxzg/go-sync`. "Syncing the fork
  with upstream" means incorporating official upstream commits, normally by
  merging upstream changes, not writing custom modifications to upstream files.
- Review upstream monthly during maintenance, including commits since the last
  incorporated revision, not only releases. This is not an unattended schedule
  or standing permission to fetch, merge, deploy, commit, or push.
- In an authorized maintenance pass, fetch for comparison, review changes and
  compatibility, then obtain approval for the merge. Preserve fork history and
  unrelated work. If conflicts require custom edits outside `sync-lite/`, stop
  and discuss the resolution rather than silently choosing it.
- Record the incorporated upstream revision and validate the reused API/auth
  behavior, SQLite compatibility, and sync-lite regressions before deployment.
  Make any needed custom adaptations inside `sync-lite/` only.

## Workflow And Safety

- **Private signing material: do not open, list, search, copy or print
  `.release-keys/` or the separate passphrase file.** Never include them
  in Git, fixtures, logs, screenshots or archives. Only the bounded release
  signing helper may access these files for authorized signing operations.
  Use the published public verification key or its fingerprint for checks.
  Never replace or regenerate existing keys automatically. VM tests must use
  disposable signing material, never the release key.

- Use permanent reviewable helpers for environment setup, pipelines, command
  chaining, interpreter flags, timeout wrappers and repeated network probes.
  Approval requests use the bare helper entry point and that same prefix; once
  approved invoke its bounded modes directly, never wrap it in shell/env prefixes.
  Run inspection, formatting and validation separately. Do not build arbitrary
  command/passthrough wrappers or bypass denied operations. Explain new side
  effects before extending an approved helper. `scripts/validate-remediation.sh`
  pins this series' installed compiler and exposes fixed synthetic checks only.
  Shell examples with environment prefixes/pipelines in user instructions are
  manual operator recipes, not exceptions for agents. Use a documented fixed
  helper mode; if none fits, propose a bounded helper during an authorized code
  pass instead of running the recipe or creating tooling in a docs-only pass.

- Preserve unrelated edits and historical records. Use synthetic isolated
  fixtures for tests; never use live sync chains, browser profiles, phones,
  SQLite files, certs, keys, local `.env`, backups, or private diagnostics without
  specific authorization and a necessary task scope.
- A documented command is not authorization to run it. Do not restart production
  services, copy credentials, restore data, or touch real devices during testing.
- Consistent backups require quiesced writers or a supported snapshot procedure.
  Retain required WAL state; do not infer backup safety from file sizes or remove
  journal files manually. A backup does not authorize a restore.
- Preserve authentication, version checks, and write acceptance. Diagnostic
  logging does not authorize changing stored data, accepting stale writes, or
  bypassing conflicts. Production data changes require a fresh consistent backup,
  reviewed preconditions, explicit scope, and subsequent operator validation.
- The 0.4 request adapter deliberately folds upstream's consecutive Disable and
  Clear datastore calls into one atomic clear transaction, retaining metadata
  for cache invalidation. Preserve this bridge when syncing parent command code;
  a cancelled request must not leave only the disabled marker committed. General
  multi-entry Commit is still not an atomic batch or automatically retryable.
- Normal quota counters need not equal live-row counts: initial server roots
  are inserted outside the counter increment path. Never infer lost data or
  silently recount from a mismatch. Accounting changes need characterized
  lifecycle tests and explicit, freshly checked baselines.
- Do not recommend toggling a combined History and tabs setting to clear Sessions
  metadata. Disabling History can remove imported visits; server-side History
  expires after 14 days, so a lossless re-download cannot be assumed. See the
  [manual-testing warning](MANUAL_TESTING.md#diagnosing-persistent-commit-conflicts).
- Before deploying binary, dependency, or SQLite changes, require a consistent
  backup and isolated upgrade/read-write/restart/integrity checks using synthetic
  representative databases from the prior version. Determine migration needs
  explicitly and verify rollback compatibility; an older binary may not read a
  newer schema. Never migrate, reset, or restore valuable live data implicitly.
- Keep `.env`, binaries, and SQLite runtime artifacts out of commits. Preserve
  `.env.example` and other sanitized templates. Package only intended artifacts.
- Public documentation uses generic hosts such as `go-sync-lite.your-domain.com`
  or `your-server`, never provider-specific examples or personal paths. Public
  repository attribution, including the `luxzg` fork URL, is acceptable.
- For authorized code work, the documented commands run from `sync-lite/`:
  `./scripts/check.sh`, `./scripts/test-upgrade.sh`, `./scripts/smoke-test.sh`,
  `./scripts/security-check.sh`, and `./scripts/build.sh`.
  `GOWORK=off go test ./...` and `go build -o sync-lite .` remain valid.
  The preferred deployment artifact is `dist/sync-lite-linux-amd64`, built with
  CGO disabled. Verify it with `--version`; do not deploy a stale earlier build.
  Format touched Go files with `gofmt`; use `git diff --check` on intended changes.
  Inspect relevant code/helpers before relying on commands in a new code task.
- `scripts/run-with-env.sh` remains a development launcher. Check/upgrade/smoke
  helpers own their temporary synthetic state and processes. The upgrade helper
  archives an explicit source allowlist from `0.2` baseline `1c0d957`; it never
  reads or restores a live database. Use the [signed wizard](README.md#signed-installer)
  for fresh installs and adoption of standard static 0.5/0.6/0.6.1 systems.
  Managed 0.7 alphas and later use the installed CLI or optional LAN UI
  [update workflow](README.md#later-updates), not the standalone source
  script or a manual binary swap. Never use production for agent validation.
- Run relevant safe checks during authorized implementation. Report agent-run
  automation, user-run local tests, remote device tests, and field use separately.
  Past passing tests and user reports do not prove complete protocol/security coverage.
- Ask the user to install missing tools with exact commands and a short reason;
  do not silently install packages or update the shared skill.
- In this contributor workspace, always select installed Go from `~/sdk/`, not
  the shell/system default. Inspect available versions at the start of code work
  and deliberately adopt a compatible newer version with validation and a
  maintenance record; keep helper pins aligned. Shared optional headless UI tools
  live at `~/dev/playwright-tools`, not a new per-project Playwright install.
  The opt-in admin UI can be tested using `./scripts/test-review-ui.sh`
  with a loopback TLS fixture and a disposable browser. Never use real browser profiles.
  Future shared SDK/tool locations follow the same
  user-managed convention.
- The October 2026 maintenance baseline is recorded in MAINTENANCE. Go 1.26+
  is required; October checks used Go 1.26.9, and the November 0.4 checks/artifacts
  used Go 1.26.10, govulncheck, and ShellCheck. Check actual
  toolchain/dependency versions again at the next maintenance pass. Keep modernc's
  libc dependency pinned to its upstream-required version, not an arbitrary
  independent upgrade. Compiler/library updates require rebuilt artifacts.
- The user granted standing commit/push authorization on 2026-10-19: after a
  coherent authorized pass or part of a larger task, validate and review the
  intended changes, commit, and push without asking again. Honor explicit holds
  on committing or pushing. If push fails, report the failure and ask the user
  to push; do not force-push or leave completed work unpublished without reason.
  This does not authorize new work, upstream merges, deployments, or data changes.
- Review the entire worktree, then stage with `git add -A` (user convention).
  Stop for unexpected unrelated edits; do not silently stage or undo them.

## Versioning And Records

- The completed 2026-11-06 remediation series was developed on
  `audit-remediation-0.4` and integrated into this fork's `master` with explicit
  user approval. See [AUDIT_REMEDIATION.md](AUDIT_REMEDIATION.md). Keep the
  historical per-finding commits; do not rewrite or squash their evidence.

- Version `0.6.1`, dated 2026-12-13, is the security and compatibility patch
  for 0.6. The operator reported deploying 0.6.1 with approval enabled. Preserve the local
  clear payload guard, per-decision generation, backup validation, paging and
  key spelling checks on upstream updates. Documentation-only updates do not bump version.
- The operator approved [stable 0.7](RELEASE_NOTES_0.7.md) on 2026-12-17
  after alpha.4 CLI upgrade and two-way tabs/history checks. Stable builds
  include the full matrix; managed updates cover only static Linux amd64.
  Preserve opt-in administration independent from persisted chain policy;
  never implicitly open a protected installation. Web maintenance requires
  explicit permission. No background GitHub traffic. Keep CLI parity and
  use the same local worker, signed static amd64 packages and verified
  backups. Never silently restore a database. For 0.7+ use the separate
  `sign` step after `build` and before `verify` and publication.
  Keep the signed `first-install.sh` stable across tags. Never change its
  checksum pin just to unblock a build. See the [release contract](DEVELOPMENT_SETUP.md#release-artifact-preparation).
- The 0.6 alphas used increasing `0.6-alpha.N` tags, x86-64-only packages,
  and were never marked latest. Stable 0.6 restores the full 0.5 target matrix.
  Keep review off by default. When on, require chain admission after upstream
  authentication but before all sync commands, including both endpoint aliases.
- Use `scripts/github-release.py` only for authorized GitHub publication, after
  a successful local package build and verify. Its fixed modes check the target,
  push the branch and tag, upload a draft, check remote asset digests, and publish.
  The helper never deploys or grants authorization for those actions. After
  publishing, run its `roundtrip` check for public discovery and downloads.
- The user explicitly accepts unrepaired historical tokens for 0.4. No replay,
  retimestamping, chain reset or private-data work is part of release preparation.
  The approved fork-local merge is not a fresh upstream merge or a deployment.
- `scripts/release-artifacts.sh` is the fixed build/verify/test entry point for
  Linux release archives, source, notices and integrity/build/runtime
  reports. It requires clean committed source and installed Go 1.27.5 from
  `~/sdk/`; inspect it before use. Final artifacts must match the final committed
  revision. Outputs stay ignored in `dist/`; do not force-add binaries. The helper
  never tags, publishes GitHub releases, deploys or reads live data. Both amd64
  archives receive synthetic smoke checks. Other architectures are experimental.
  Use static modernc by default and check optional mattn's runtime requirements.
- The 1.27.5 helper pin preserves the release toolchain. Use the shared scanner
  under `~/sdk/go-tools/go1.27.5/govulncheck` for this SDK. Review
  newer installed SDKs at the next code/maintenance pass,
  then deliberately update pins and rerun compatibility checks if adopted.
  Do not change the language minimum just to match a locally installed compiler.
- A fresh clone does not contain ignored `dist/` artifacts or local evidence.
  Source integration, committed documentation, local packaging, remote release
  publication and operator deployment are separate states. A docs-only pass
  does not rebuild binaries or prove their current presence/integrity. Future
  authorized distribution must select and verify its intended committed source;
  do not relabel an older artifact as built from a newer documentation commit.
- The 0.4 local follow-ups added tests, a fixed `followups` validation mode
  and the [legacy-token strategy](LEGACY_TOKENS.md). Historical replay/cursors require a separate explicit protocol/
  data-safety pass. Do not mistake characterization tests of known omissions for
  a claim that they are repaired, or expand this scope into optional backlog work.
- Code changes require a version change. Components are integers:
  `0.9` is followed by `0.10`, not automatically `1.0`.
- Prepend CHANGELOG entries, newest first, including documentation-only changes.
  Use `## docs - YYYY-MM-DD HH:MM TZ (timezone)` or the version in place of
  `docs` for code releases. Obtain the current local time for each new entry.
  Preserve historical facts; where time/timezone was not recorded, say so rather
  than inventing it. The user authorized chronological reordering of old entries.
- TODO contains only open work; archive completed, skipped, dropped, or deferred
  decisions in FINISHED_TASKS. Keep proposals distinct from authorized implementation.
- Record late decisions and field observations with their evidence and limits.
  The longer-term field report is 2026-09-13: updated Debian Flatpak and Android Nightly
  APK clients resume sync after downtime, service restarts, and server reboots.
  README records the tested categories and limits; do not call this agent testing.
  Automated `0.3` validation on 2026-10-19 is separate from those `0.2` browser
  field results. Do not claim MIPS build/runtime success without user evidence.
- The 2026-10-19 `0.3.1` operator checks confirmed bookmark delivery and remote
  edits, fresh groups, open tabs, and history between desktop and Android.
  Arrival delays were not measured precisely; do not imply complete coverage.
- `0.3.1` includes opt-in `SYNC_LOG_CONFLICTS=1` diagnostics. Keep logs bounded
  and limited to fixed reasons and numeric data types; never add IDs, versions,
  names, URLs, keys, or payloads to these diagnostics. Logging must not change
  write acceptance or authentication.
