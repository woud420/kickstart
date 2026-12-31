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
- `typescript` or `ts`: Bun + Hono on `Bun.serve`
- `rust`: Actix-web
- `cpp`: C++20 + CMake
- `go`: minimal `net/http`

Execution model:

- `container`: default service runtime
- `cloudflare-workers`: TypeScript or Rust Worker scaffold. Singular forms such as `cloudflare-worker` are accepted aliases, but docs should use the plural canonical name.

Pass `--helm` to generate a chart for a Python, TypeScript, Rust, or Go container
service. Both probes use `/healthz` for FastAPI, Rust, and Go or `/health` for
minimal Python. TypeScript uses `/healthz` for liveness and `/readyz` for
readiness. Each supported image declares a numeric non-root user so kubelet can
start the container under the chart’s `runAsNonRoot` policy. The C++ starter is a one-shot executable and rejects `--helm`.

Implemented service extensions:

- `--database mysql` (Python/FastAPI, Rust and TypeScript containers; see the [MySQL contract](contracts/mysql-extension.md))
- `--database postgres`
- `--database sqlite` (Python/FastAPI, Rust, and TypeScript containers; see the [SQLite contract](contracts/sqlite-extension.md))
- `--cache redis`
- `--auth jwt`

Support is intentionally narrow:

- Python/FastAPI container services support Postgres, SQLite, MySQL, Redis, and JWT.
- Rust container services support SQLite, MySQL, Redis, and JWT.
- TypeScript container services support Postgres, SQLite, MySQL, and JWT.

Other language/runtime/framework combinations fail loudly.

Sample code:

- `--example` adds sample users code to a Python/FastAPI container service: an
  in-memory `/users` route, service, entities and DTOs, plus a users migration
  (the Postgres users schema with `--database postgres`; SQLite and MySQL keep
  their own seeds). Every other service profile and project type refuses it.
- Without it, a Python service has its health route, its smoke test, and only
  the files its extensions add. `.env.example` lists exactly the generated
  `Settings` fields: `SERVICE_NAME`, `ENVIRONMENT`, `HOST` and `PORT`, plus
  `SQLITE_PATH` with SQLite or `DATABASE_URL` with MySQL. The Postgres, Redis
  and JWT helpers take their URL or secret as an argument, so they add no
  settings.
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

## Existing Repos

Each command's contract defines its exit codes and output.

| Command | Use it to | Contract |
| --- | --- | --- |
| `kickstart plan REPO` | Show how each fenced managed doc differs from what the current standard renders from the manifest. A doc the ownership map records as a seed, or does not record, is listed as `not-managed` and not compared. Read-only. | [Plan Command Drift Scope](contracts/plan-drift-scope.md) |
| `kickstart drift REPO` | Check recorded managed docs, Makefile targets and CI job identities, and that each recorded manifest fact still has evidence in the repository. Read-only. | [Scaffold Drift](contracts/scaffold-drift.md) |
| `kickstart adopt REPO` | `--check` reports the repo against the standard: Level 1 conformant without a manifest, Level 2 managed with one. Without `--check` it previews the fenced regions that differ from the current standard; `--apply` writes them. | [Adoption Tiers](contracts/adoption-tiers.md), [Managed Region Re-render](contracts/managed-region-rerender.md) |
| `kickstart amend REPO` | Correct one recorded fact (`--set FACT=VALUE` or `--unset FACT`), such as an extension the project replaced, and re-render the regions rendered from it; `--apply` writes. | [Manifest Amendment](contracts/manifest-amendment.md) |
| `kickstart ownership PATH...` | Say per file whether kickstart manages it and whether it is in sync; `--staged` reads the git index for a [pre-commit hook](operations/pre-commit-hook.md). `plan --ownership` answers per repo. | [Scaffold Ownership](contracts/scaffold-ownership.md) |
| `kickstart migrate REPO` | Plan the move of a schema 3.x manifest to 4.0; `--apply` writes it. | [Manifest Migration](contracts/manifest-migration.md) |
| `kickstart export` | `backstage` derives `catalog-info.yaml` from the manifest; `external-io` checks and prints a declared external I/O map, with no manifest needed. | [Backstage Export](contracts/backstage-export.md), [External I/O Export](contracts/external-io-export.md) |

To move a repository to a newer kickstart, run `kickstart plan REPO` to see
what the new standard changes, then `kickstart adopt REPO --apply` to apply it.
In a repository generated before `docs/README.md`, `docs/ideas/README.md` or
`docs/plans/README.md` joined the standard (kickstart 0.4.6 and older generate
none of them), the same command also creates each one that is missing and
records it when the manifest has an ownership map
([details](contracts/managed-region-rerender.md#repositories-generated-before-a-doc-joined-the-standard)).
`kickstart adopt REPO --check` also reports a root-level `SPEC.md`,
`rust-spec.md` or `PLAN-*.md` file: move it under `docs/`
([rule](contracts/adoption-tiers.md#root-level-specification-and-plan-files)).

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
no `dev` target; run a service's, frontend's or CLI's `make dev` from its own
directory. Libraries have no `dev` target either.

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
- Cloudflare Containers are not implemented. They are a future Cloudflare runtime, not the Cloudflare Worker scaffold.

Knowledge adapter:

- `none`: default; no Backstage or Obsidian metadata
- `obsidian`: adds Obsidian vault settings
- `backstage`: adds Backstage catalog/template files
- `both`: adds both knowledge-system integrations

`--knowledge` does not control the generated docs, which every project gets; see the [Scaffold Contract](scaffold-contract.md).
