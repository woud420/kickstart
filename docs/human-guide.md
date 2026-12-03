# Human Guide

kickstart creates project scaffolds so the first hour of setup is repeatable instead of hand-built.

## Project Types

| Type | Command | Use For |
| --- | --- | --- |
| Service | `kickstart create service NAME --lang python` | Backend APIs and microservices |
| Frontend | `kickstart create frontend NAME` | React/Vite/Bun apps |
| Library | `kickstart create lib NAME --lang python` | Reusable packages |
| CLI | `kickstart create cli NAME --lang rust` | Command-line tools |
| System | `kickstart create system NAME` | Composition repo containing apps, services, libs, tools, infrastructure, docs, and agent metadata |

## Service Options

Languages:

- `python`: FastAPI by default, or `--framework minimal`
- `typescript` or `ts`: Bun + Hono on `@hono/node-server`
- `rust`: Actix-web
- `cpp`: C++20 + CMake
- `go`: minimal `net/http`

Execution model:

- `container`: default service runtime
- `cloudflare-workers`: TypeScript or Rust Worker scaffold. Singular forms such as `cloudflare-worker` are accepted aliases, but docs should use the plural canonical name.

Implemented service extensions:

- `--database postgres`
- `--database sqlite` (Python/FastAPI containers; see the [SQLite contract](contracts/sqlite-extension.md))
- `--cache redis`
- `--auth jwt`

Support is intentionally narrow:

- Python/FastAPI container services support Postgres, SQLite, Redis, and JWT.
- Rust container services support Redis and JWT.
- TypeScript container services support Postgres and JWT.

Other language/runtime/framework combinations fail loudly until their templates are implemented.

Sample code:

- `--example` adds sample users code to a Python/FastAPI container service: an
  in-memory `/users` route, service, entities and DTOs, plus a users migration
  (the Postgres users schema with `--database postgres`; SQLite keeps its own
  seed). Every other service profile and project type refuses it.
- Without it, a Python service has its health route, its smoke test, and only
  the files its extensions add. `.env.example` lists exactly the generated
  `Settings` fields: `SERVICE_NAME`, `ENVIRONMENT`, `HOST` and `PORT`, plus
  `SQLITE_PATH` with SQLite. The Postgres, Redis and JWT helpers take their URL
  or secret as an argument, so they add no settings.
- The manifest does not record `--example`; the sample files are seeds you own.

For Python, selecting Postgres and JWT supplies independent helpers, not a
database-backed authentication flow. With `--example`, the sample user routes
remain in-memory.
See the [Python Postgres/JWT contract](contracts/python-postgres-jwt.md) for
migration ownership, connection setup, and the persistence boundary.

Generated Python projects keep every dependency in `pyproject.toml`: runtime
packages in the Poetry main group, and pytest, ruff, mypy, and other tooling in
the dev group. The service Dockerfile installs only the main group, so test and
lint tools never ship in the image. Each project supports the Python minors in
its CI matrix, and the Docker image uses the newest of them.

## Adopting Existing Repos

`kickstart adopt REPO --check` reports an existing repo against the standard
at two levels: Level 1 conformant is the vendor-neutral artifact set
(`AGENTS.md`, `README.md`, a Makefile with a `check` target, `.agents/skills/`,
the `docs/` areas, CI workflows) with no manifest required; a
`.kickstart/scaffold.json` claims Level 2 managed, which additionally needs
the manifest to be valid and the managed docs fence-wrapped. It never writes;
`--json` emits a machine-readable report. Exit codes: 0 claimed level
satisfied, 1 gaps found, 2 usage error. See [Adoption Tiers](contracts/adoption-tiers.md).

To move a repository to a newer kickstart, run `kickstart plan REPO` to see
what the new standard changes, then `kickstart adopt REPO --apply` to apply it.
Bare `kickstart adopt REPO` is the dry run: it prints each managed region that
differs from the current standard, with its diff, and writes nothing.
`--apply` replaces those fenced regions whole; it needs a valid manifest,
respects recorded ownership (seeds are never written), and never creates a
file, inserts a fence or writes outside a fence, except to move an
architecture README's old fenced Layout list below the fence. A managed doc it
cannot re-render (missing, unfenced, malformed or unreadable) is left alone
and reported. Exit codes: 0 nothing left, 1 such a doc remains, 2 usage error,
missing or invalid manifest, or failed write. See
[Managed Region Re-render](contracts/managed-region-rerender.md).

`kickstart drift REPO [--json]` checks recorded managed docs, Makefile target
presence and standard CI job identities. It reports missing, changed or stale
artifacts without changing files. Generated-once seeds and user prose outside
fences are excluded from those comparisons. It also checks that the facts the
manifest records still have evidence in the repository: a manifest that says
`extensions.auth: jwt` needs a JWT dependency or `src/handler/auth.*`, and one
that says `artifacts.iac: terraform` needs `infra/terraform/`. Evidence is
existence only, never file contents; a value with no rule is reported as
unchecked, not as a finding. Exit 1 also signals unavailable ownership coverage; older
repos are not assigned ownership retroactively. `adopt --check` includes this
report and fails on recorded drift or an unsupported fact. See [Scaffold Drift](contracts/scaffold-drift.md).

`kickstart plan REPO` is the matching read-only drift check for managed docs:
it re-renders them from the manifest and reports per-artifact status, with
diffs shown only inside kickstart's owned fences — your content outside a
fence is never compared or touched. `kickstart export backstage REPO` derives
a `catalog-info.yaml` the same way (derived fields fenced and refreshed;
owner and lifecycle are yours after the first emit).

`kickstart export external-io REPO --input declaration.json` exports a declared
external I/O map after checking its cited files and line ranges; add
`--format markdown` for a readable copy. It needs no manifest. See
[External I/O Export](contracts/external-io-export.md).

`kickstart migrate REPO` prints a read-only plan to move a schema 3.x manifest
to 4.0, which fresh generation emits; `--apply` writes it. See
[Manifest Migration](contracts/manifest-migration.md).
`kickstart plan REPO --ownership` shows the recorded ownership envelope; see
[Scaffold Ownership](contracts/scaffold-ownership.md).
`kickstart amend REPO --unset extensions.auth` (or `--set FACT=VALUE`) plans a correction to one recorded fact, such as an extension the project replaced or a system that now runs through Compose only, and shows the manifest diff and the managed regions it re-renders; `--apply` writes them. See [Manifest Amendment](contracts/manifest-amendment.md).

`kickstart ownership PATH... [--json] [--staged]` answers per file instead of
per repo: each path resolves to its nearest `.kickstart/scaffold.json`, across a
system's child projects, and reports whether kickstart manages it and whether its
managed region still matches the render. `--staged` reads the git index, which
is what a commit hook needs. Exit codes: 0 nothing drifted, 1 a managed path
drifted, 2 usage error. The [pre-commit hook recipe](operations/pre-commit-hook.md)
lets in-sync managed files through and blocks edits inside a fence.

## Library And CLI Options

Python and Rust are the supported library targets. Python, Rust, and TypeScript are the supported CLI targets.

CLI scaffolds use the same agent-facing architecture across languages, with framework-native command adapters:

- Rust: clap derive in `src/cli/`.
- Python: Typer app in `src/cli/app.py` with commands in `src/cli/commands/`.
- TypeScript: oclif bin scripts in `bin/`, shared command base in `src/base-command.ts`, and commands in `src/commands/`.
- `src/config/`: configuration loading.
- `src/clients/`: external API/client boundaries.
- `src/model/`: DTOs and typed data boundaries.
- `src/operations/`: command use cases.
- `src/output/`: human and machine output formatting.
- `src/error/`: errors and exit codes.

Rust CLIs keep only `src/main.rs` at the source root. Python includes `src/__init__.py` and `src/main.py`. TypeScript follows oclif and keeps `src/base-command.ts` as the only direct source-root adapter. Other languages fail loudly until they have complete package setup, source files, and validation commands.

## System Options

`system` is the aggregate project type. The old `mono` and `monorepo` aliases
were removed; `kickstart create system <name> --workspace-tooling bun-turbo`
reproduces their Bun + Turbo default.

Provider target:

- `multi`: AWS, GCP, and Cloudflare entrypoints
- `aws`, `gcp`, `cloudflare`: provider-specific entrypoints
- `none`: no provider targets. This only empties the provider list: the
  selected platform profile still generates Terraform, the deploy workflow and
  its Kubernetes or Worker files. For a system without them, use
  `--runtime local`.

Platform profile (`--runtime`):

- `kubernetes`: Kustomize by default, Helm with `--helm`
- `cloudflare-workers`: Wrangler-oriented Worker runtime notes
- `hybrid`: Kubernetes plus Cloudflare Workers
- `local` (aliases `compose`, `docker-compose`, `local-only`): Docker Compose
  only. The scaffold has the Compose file and the system wiring, but no
  `infra/k8s/`, no `infra/terraform/`, no `.github/workflows/deploy.yml` and
  no Terraform or Kubernetes Make targets. The manifest records
  `execution.platforms: ["local"]`, only the `local` and `ci` artifacts, and
  no provider targets.

Choose `local` while the system only needs to run on developer machines and in
CI, which is where most systems start. Choose `kubernetes`,
`cloudflare-workers` or `hybrid` once you know where it will be deployed.
`local` has no provider targets, so it rejects `--cloud aws`, `gcp` or
`cloudflare` and `--helm`. Moving a local system to a deployment profile later
is left to the project: kickstart has no migration command for it. One way is
to generate a throwaway system with the target profile and copy the
infrastructure and workflow files you need.

Workspace tooling:

- `none`: default; no root language/package manager assumption
- `bun-turbo`: emits root `package.json`, `turbo.json`, `bunfig.toml`, shared TypeScript config, and `packages/`

Projects inside a system:

Create a service, frontend, library or CLI in one of the system's component
slots (`apps/`, `services/`, `libs/` or `tools/`) and kickstart wires it into
the system:

```bash
kickstart create system platform --runtime local
kickstart create service api --lang python --root platform/services
kickstart create frontend web --root platform/apps
```

`kickstart create` reports that it is creating a member of `platform`. The
member's manifest records `project.repo_layout: system-member`, and it gets no
`.github/` directory, because GitHub reads workflows and Dependabot settings
only at the repository root. The root's `make install`, `make test`,
`make check` and `make build` run the same target in every member, found when
the command runs (`build` only where the member's manifest declares one), and
the root `test.yml` workflow runs each member's `make check` with its language
toolchain. `make children` lists the members; `make check CHILDREN=` runs only
the root's own checks, and `make check CHILDREN=services/api` runs one member.

Every system root has `infra/docker/docker-compose.yml`, which declares no
services: kickstart does not invent a database, cache or app container for the
root. Add a service for each contained project you want to run locally, with its
directory as the build context (`../../services/api` for `services/api`). Until
one exists, `make compose-up` fails with Docker Compose's `no service selected`
and `make compose-down` only warns that there is nothing to remove. The root has
no `dev` target; run a member's `make dev` from its own directory.

A project inside the system but outside those slots stays standalone, and so
does a system created inside another system; kickstart prints why. A system
generated by kickstart 0.4.6 or older does not run its children, so projects
created in its slots also stay standalone and keep their own CI. `--gh` is
refused for a member: the repository belongs to the system root. Add members
you want Dependabot to scan to the root `.github/dependabot.yml`.

Artifact model:

- Dockerfiles build container images.
- Kubernetes is the platform for container workloads.
- Kustomize and Helm are Kubernetes artifact styles.
- Wrangler is the Cloudflare Worker artifact path.
- Cloudflare Containers are not implemented yet. Treat them as a future Cloudflare runtime, not as the current Cloudflare Worker scaffold.

Knowledge adapter:

- `none`: default; no Backstage or Obsidian metadata
- `obsidian`: adds Obsidian vault settings
- `backstage`: adds Backstage catalog/template files
- `both`: adds both knowledge-system integrations

Generated project docs are not optional. Every project gets `AGENTS.md`, `docs/architecture/`, `docs/contracts/`, `docs/operations/`, `docs/decisions/`, and `.kickstart/scaffold.json`. The docs and `AGENTS.md` are the repository's orientation interface; `.kickstart/scaffold.json` is kickstart's machine-readable scaffold state for tooling.

## Building On Top

Prefer extending the typed plan layers before adding generator branches:

- Directory plans live in `src/generator/layouts.py`.
- Template plans live in `src/generator/template_plans.py`.
- Service language setup plans live in `src/generator/language_setup.py`.
- The generated scaffold contract lives in `src/generator/scaffold_contract.py`.
- Stack choices live in `src/stack/`.
- System generation currently lives in `src/generator/monorepo.py` and `src/templates/monorepo/` for historical compatibility.

When adding a new scaffold option, add generated-output tests for the affected project type before refactoring that path.

## Project Tooling

kickstart supports Python `>=3.12,<3.15`. Use `make check` before committing. Use `make package` for wheel/source builds and `make binary` to build the local kickstart binary (a PyInstaller `--onedir` payload under `dist/kickstart/`).
