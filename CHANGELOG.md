# Changelog

Notable changes per release. The website release section
(`website/src/site/content.ts`) carries the same entries and is
test-enforced to include the current `pyproject.toml` version — in
`bun run check`, per-PR CI, and the release workflow's verify job — so
the website source cannot fall behind a version bump. Deployed-site
parity is a release-time property: the site updates when the release
tag's Deploy Website job runs, and the weekly release-drift check fails
if a merged version ever sits untagged.

Release mechanics live in [docs/release-policy.md](docs/release-policy.md).

## v0.5.0 - 2026-12-30

Services can now start with MySQL or SQLite in Python, Rust and TypeScript, and
TypeScript projects run on Bun. Projects created inside a system are wired into
its checks, and existing repositories can move to the current scaffold standard
with `kickstart adopt --apply`. This release also adds a Homebrew tap,
Compose-only systems, and generated HTTP route policies.

### Added

- `--database mysql` for Python/FastAPI, Rust and TypeScript container services,
  and `--database sqlite` for Rust and TypeScript container services. Each adds a
  client, tests and an operations guide.
- `kickstart adopt REPO` previews the managed docs that differ from the current
  standard, and `--apply` updates them. It also creates and records the managed
  docs added since the project was generated.
- `kickstart amend` corrects one fact recorded in `.kickstart/scaffold.json` and
  re-renders the managed docs that depend on it.
- `kickstart ownership PATH...` reports whether each path is managed by kickstart
  and in sync. `--staged` reads the Git index, for use in commit hooks.
- `kickstart drift` and `adopt --check` report recorded facts, such as JWT auth or
  Terraform, that the repository no longer supports.
- `kickstart create system NAME --runtime local` generates a Docker Compose system
  without Kubernetes, Terraform or a deploy workflow.
- `--route-policy-origin` generates an HTTP route policy for a service, checked by
  `make check`, and an action that checks a deployment against it.
- Every standalone project and system gets a Dependabot configuration, a docs
  index, and `docs/ideas/` and `docs/plans/` with their naming rules.
- Install with Homebrew: `brew install woud420/tap/kickstart`.
- The website has usage guides and reference pages, with Markdown exports for
  agents.

### Changed

- Generated TypeScript projects run, test, lint and build on Bun. Only a Worker's
  `make dev` still needs Node.js 24 or later, because `wrangler dev` does not serve
  requests under Bun.
- Generated TypeScript projects lint with type-aware Oxlint and Cloudflare's shared
  rules instead of ESLint. `console` calls are warnings and do not fail
  `make check`.
- A project created in a system's component slot is a member of that system. The
  system's `make` targets and CI run its checks, and it has no `.github/` of its
  own.
- New Python services start with a health route only. `--example` adds the sample
  users code, and for PostgreSQL its migration.
- New system Compose files start empty, without placeholder app, PostgreSQL and
  Redis services.
- Generated Python projects support Python 3.12 to 3.15, use Poetry 2.5.2 and
  declare dependencies only in `pyproject.toml`. Generated projects also pin
  TypeScript 7.0.2, Rust 1.100.0 and Bun 1.5.0.
- `kickstart plan` checks only the docs the project records as managed, matching
  `adopt`.
- `adopt --check` requires `docs/ideas/` and `docs/plans/`, and reports spec and
  plan files left at the repository root.
- The architecture README's Layout list belongs to the project. kickstart no longer
  checks or rewrites it.
- CLI telemetry turns off IP-based location enrichment.

### Fixed

- Generated Rust container services listen on every interface. They listened only
  on loopback, so a published container port got no response.
- Generated Helm charts run services as a numeric non-root user and probe routes
  the service serves. `--helm` is refused for C++, which has no HTTP server.
- Python service images no longer include test and lint tools.
- `kickstart uninstall` exits 0 when it removes the copy it runs from, and
  `--clean-path` cleans the shell file.
- `kickstart create` fails when a setup step cannot write a file, instead of
  reporting success.
- `kickstart migrate` says when a manifest is already on schema 4.0.
- `kickstart --help` and other commands that need no network or manifest checks no
  longer load the libraries for them.

### Removed

- The `mono` and `monorepo` project types. Use `kickstart create system NAME
  --workspace-tooling bun-turbo`.

### Upgrading from v0.4.6

Update kickstart with `brew upgrade woud420/tap/kickstart` for Homebrew, or
`kickstart upgrade` for a standalone install.

Existing projects keep working as they are, but `adopt --check` reports the new
docs as missing. In a repository with a schema 4.0 manifest, run `kickstart adopt`
to see the changes and `kickstart adopt --apply` to write them. Migrate older
manifests first with `kickstart migrate --apply`.

kickstart v0.4.6 and older cannot read a manifest written by v0.5.0, so update
kickstart for everyone who works on a project, and in its CI, before applying.
`adopt` updates managed docs and the manifest only. It does not change
application code, so the fixes to generated services above do not reach existing
projects.

## v0.4.6 - 2026-10-20

Scaffolds now record their provenance and ownership in schema 4.0 manifests,
with explicit migration from older schemas and read-only drift checks. This
release also adds declared external I/O exports, SQLite for Python services,
JWT helpers for TypeScript services, and refreshed website and release pages.

### Added

- Schema 4.0 manifests record generator provenance, project language and framework,
  service execution profiles, and per-file ownership. `kickstart migrate` plans or
  applies migrations from schemas 3.0, 3.1, and 3.2 without inventing metadata.
- `kickstart plan --ownership` inspects the recorded ownership envelope, and
  `kickstart drift` checks managed files, Makefile targets, and CI job structure.
  `adopt --check` includes recorded drift findings.
- `kickstart export external-io` exports a declared partial I/O map after checking
  its shape and source citations; unknowns remain explicit and source semantics
  remain caller-supplied.
- Python/FastAPI container services support SQLite, and TypeScript container
  services include JWT authentication helpers and infrastructure-free tests.

### Changed

- CLI failure handling and source boundaries are clearer, with broader
  adversarial test coverage and less duplicated source and test policy.
- Generated-project evaluation serializes targets that share a Bun workspace;
  the bootstrap matrix also covers Go services and the frontend scaffold.
- The website leads with installation and the agent contract, redirects `www`
  to the apex domain, and deploys through Alchemy v2 with narrower token scopes.
- READMEs and release pages lead with concise summaries and link to detailed
  documentation. Release publishing renders its body from the changelog summary.

### Fixed

- Generated frontend configuration uses Vite's own plugin types, keeping Vitest's
  test options in its command. Fresh installs typecheck even when Vitest resolves
  a different Vite version; PR evals now check the frontend scaffold as well.

## v0.4.5 - 2026-09-02

Self-upgrade reliability release. Managed installs are no longer replaced from
inside their own running payload, the nested layout left behind by pre-`v0.4.4`
updaters is repaired automatically, and package initialization cycles are gone
from both kickstart and the generated Python service scaffold.

### Fixed

- `kickstart upgrade` activates every managed payload through a staged process
  handoff: the running binary stages the payload under the OS temporary
  directory, hands off to it, and the staged process replaces
  `<app_root>/current` from outside it before handing off to the activated
  launcher, which removes the staging directory and reports the result.
  Replacing the payload in-process removed the running PyInstaller executable
  underneath itself (the swap completed, the process exited non-zero).
- `kickstart upgrade` inspects the managed layout before concluding it is
  already up to date. A payload nested under `<app_root>/current/.kickstart`
  by a pre-`v0.4.4` updater is reactivated in the canonical location even when
  no newer release exists; the public launcher path is preserved and the
  `repaired` telemetry outcome records the same-version repair.
- `kickstart install --force` refuses to run from a payload nested inside its
  own destination app root instead of deleting itself, and points at
  `kickstart upgrade`.
- `kickstart upgrade` output renders its markup instead of printing literal
  `[cyan]`/`[green]` tags.
- Generated Python services import the in-memory repository from
  `model.repository` instead of re-exporting it from the `model` package,
  removing the model/repository import cycle in generated code.

### Changed

- `src.model.dto` and `src.stack` no longer re-export their submodules'
  names; import telemetry DTOs and `stack_registry` from their defining
  modules.
- `KICKSTART_RELEASE_URL` overrides the release lookup so release-binary smoke
  tests can serve a local fake release. `scripts/ci/legacy-layout-smoke.sh`
  reproduces the pre-`v0.4.4` nesting with a real old release and proves the
  repair, idempotency, the refused self-install, and an upgrade through the
  handoff.

### Upgrading from v0.4.4

The upgrade into `v0.4.5` is still performed by the `v0.4.4` updater, which
replaces the payload in-process. Expect the swap to complete and the old
process to exit non-zero with a PyInstaller "moved or deleted" message. Run
`kickstart upgrade` again: the `v0.4.5` binary reports `already up to date`
on a healthy layout or repairs a nested one. Later upgrades use the handoff.

## v0.4.4 - 2026-07-19

Managed-docs, catalog-export, and upgrade-reliability release. Kickstart can
inspect its managed documentation and derive catalog metadata without touching
human-owned content, while installed upgrades converge safely on one payload.

### Added

- `kickstart plan REPO [--json]` re-renders managed documentation from the
  scaffold manifest and reports drift inside explicit ownership fences without
  modifying the repository.
- `kickstart export backstage REPO` creates or refreshes a deterministic,
  fenced `catalog-info.yaml` while preserving human-owned fields.
- Generated documentation uses typed projections and ownership fences, and
  `kickstart adopt --check` distinguishes conformant repositories from managed
  repositories with a usable scaffold manifest.
- Eligible release commands use default-on pseudonymous usage feedback through
  a closed, data-minimized event contract. `kickstart telemetry status`,
  `disable`, `enable`, and `reset-id` provide explicit controls; persistent and
  environment-level opt-outs always win, and source checkouts, CI, tests, and
  evals remain suppressed.

### Changed

- Release and evaluation automation now fails loudly when a version is
  untagged, a release is missing, or the deployed website does not match the
  release tag.
- Error models and import boundaries are explicit, template-rendering failures
  retain actionable context, and repository checks guard those contracts.

### Fixed

- `kickstart upgrade` repairs older nested managed payloads, preserves one
  stable launcher and app root across repeated upgrades, and stages bundle
  replacement with rollback for ordinary activation failures.

## v0.4.3 - 2026-06-26

Repo-quality release: no change to generated project behavior or installed CLI,
but the development and release machinery around kickstart got materially better.

### Added

- SessionStart hook (`.claude/hooks/session-start.sh`) bootstraps the Claude
  Code on the web sandbox: pins Poetry to a supported interpreter, installs
  Python and website dependencies, so `make check` and the website checks work
  immediately in a fresh remote session.
- Tiered eval runner: `scripts/run_evals.py --tier smoke|pr|full` runs the eval
  suite from one entrypoint with a single summary table and a non-zero exit on
  any failing step.
- Scaffold-weight regression baselines: `token_savings_eval.py --check-baselines`
  fails when generated output changes file count or drifts beyond ±10% of the
  committed `tests/fixtures/scaffold-weight-baselines.json`; `--update-baselines`
  acknowledges deliberate changes. The regression guard for the token-efficiency
  promise, modeled on practices studied from the headroom benchmark suite
  (`docs/decisions/headroom-benchmark-learnings.md`).
- Test coverage: `make coverage` measures `src/` + `ci/` (88.1% baseline); a CI
  job uploads to Codecov (fail-soft without the token). The README leads with
  CI, Release, Scheduled Evals, Codecov, and latest-release badges.

### Changed

- Docs and the `kickstart` skill standardized scratch paths on `/tmp` (the
  macOS-specific `/private/tmp` is not canonical on Linux sandboxes).

## v0.4.2 - 2026-06-12

Installed binaries report the release they came from, the release pipeline
runs green end to end, and generated metadata got cheaper for agents to read.

### Fixed

- `kickstart version` reports the installed release again. The 0.4.1
  binaries printed `v0.4.0` because the release bumped `pyproject.toml`
  but not the runtime `src/__init__.py:__version__` that the CLI reads.
- CLI exit codes are trustworthy: unsupported project types, failed or
  skipped creation (existing directory), and misapplied options
  (`--helm` on a CLI) now exit non-zero with specific errors instead of
  printing a warning and exiting 0.
- Project names are validated (lowercase, starts with a letter; letters,
  digits, dashes, underscores). Path traversal via names like `../evil`
  previously wrote outside `--root` with a success banner.
- `kickstart adopt --check --json` emits raw JSON; it previously routed
  through rich, which hard-wrapped long paths (invalid JSON) and ate
  bracketed path segments.
- Generated Python JWT services pass their own `make check` again
  (modern `type` aliases instead of `TypeAlias`, import-block spacing),
  and password hashing uses maintained `bcrypt` directly — the new
  generated tests caught `passlib` breaking against `bcrypt>=4.1`.
- Generated Rust toolchain pin bumped to 1.88 (extension dependency
  trees now require it; caught by generating and checking for real).
- Generated Python Makefiles no longer leak the project into an active
  virtualenv: `POETRY_IGNORE_ACTIVE_VIRTUALENVS` is not a real Poetry
  setting, so running `make install` inside any activated venv installed
  the generated project there. The Makefiles now unset `VIRTUAL_ENV` so
  Poetry always uses the in-project `.venv`.
- A 20-run cold-start agent evaluation surfaced and fixed four more
  generated-project bugs: the minimal-framework Python service failed
  strict mypy and disagreed with its own smoke test; Rust services with
  extensions stopped compiling when `time >= 0.3.48` met actix-web's
  `cookie 0.16` (the generated Cargo.toml now pins `time < 0.3.48` with
  a removal note); the C++ Makefile's `**` globs silently matched
  nothing under `/bin/sh` and hid unformatted sources (now `find`-based,
  sources clang-format-clean); Helm charts hardcoded `example-service`
  instead of the project name (now parameterized).
- First-contact ergonomics from the same evaluation: `--version` flag,
  `--root` defaults to the working directory instead of prompting,
  enumerated project types/languages and an examples epilog in
  `create --help`, and a post-create next-steps line naming `make check`.
- `kickstart adopt --check` now verifies the Makefile exposes a `check`
  target instead of only checking existence, and documents its exit
  codes (0 complete / 1 gaps / 2 usage error).
- The interactive wizard exits with a specific message on EOF instead of
  dumping a traceback and exiting 0.
- The release website deploy job no longer fails on Alchemy's CI
  local-state-store guard. The Worker and its custom domain deploy with
  `adopt: true`, so ephemeral CI state converges on the same named
  resources; optional `ALCHEMY_PASSWORD` / `ALCHEMY_STATE_TOKEN` secrets
  upgrade deploys to a persistent Cloudflare state store.

### Added

- `kickstart adopt --check`: read-only inspection of an existing repo
  against the scaffold standard, with `--json` output for agents and CI.
  Writing/applying remains a future, explicit step.
- `make release-check` (and the release workflow) now fails when
  `pyproject.toml` and `src/__init__.py` disagree, closing the version
  desync class of bug for good.
- Website changelog: the release section now lists every release with
  curated highlights, kept current by tests; showcased command examples
  are regenerated and verified against real output in CI.
- Evals: bootstrap gate (kickstart must bootstrap a kickstart-like project
  that passes taste rules and its own `make check` — four cases gate every
  PR, the full matrix runs weekly against live toolchains), token-savings
  measurement, and byte-identical determinism tests.
- Generated projects ship real tests instead of `assert True`: services
  verify their own health route, and every selected extension carries
  infrastructure-free tests (JWT roundtrip/tamper/password, Redis and
  Postgres client behavior — Python, Rust, and TypeScript). A
  `capability-tests` eval rule fails any scaffold whose manifest declares
  a capability no test exercises.
- Generated `docs/architecture/README.md` is a real module map (each
  directory with its purpose, selected capabilities, where to start
  reading) instead of a bare heading — written for humans navigating
  agent-written repos.
- Auto-tagging: merging a version bump to `master` creates the release tag
  automatically (gated on `make release-check`, idempotent, requires the
  `RELEASE_TAG_TOKEN` secret so the tag push can trigger the release).

### Changed

- `.kickstart/scaffold.json` schema 3.0: the static `option_semantics`
  glossary is replaced by a `semantics` URL pointing at
  `docs/scaffold-contract.md`, shrinking every generated manifest by more
  than half (~295 tokens saved per agent read, per repo).

## v0.4.1 - 2026-06-04

Generated projects behave the way their scaffold contract says across
languages, and binaries install with one command.

### Changed

- Every generated Makefile exposes the same canonical verbs
  (`install, dev, test, lint, fmt, format-check, typecheck, check, build`,
  plus `docker-build` where applicable) across Python, Rust, Go,
  TypeScript, and C++.
- Generated Python CI consumes the pinned Poetry version from the
  toolchain source of truth instead of an unpinned install.
- Release binary matrix focused to py3.14 on linux-x64, linux-arm64, and
  macos-arm64; other platforms install from PyPI.

### Fixed

- Python service containers install runtime dependencies, expose their
  port, and bind to `0.0.0.0` so the generated image actually serves.

## v0.4.0 - 2026-05-06

First supported baseline.

### Added

- Typed specs, layout plans, stack registry, template plans, and
  agent-readable scaffold docs (`.kickstart/scaffold.json`, `AGENTS.md`,
  `docs/contracts`, `docs/operations`, `docs/decisions`).
- Service extension capabilities: Postgres, Redis, and JWT across
  supported languages, validated as an explicit capability matrix.
- Cloudflare provider and Worker scaffolding, including TypeScript and
  Rust Workers, with the website itself served by a kickstart Worker.
- Linux/macOS binary release workflow with SHA-256 checksums and a
  one-line install script.

Older history lives in the
[GitHub releases](https://github.com/woud420/kickstart/releases).
