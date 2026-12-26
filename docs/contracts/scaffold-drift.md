# Scaffold drift check

`kickstart drift REPO [--json]` checks the managed envelope recorded in a
schema-4 manifest, and whether the repository still shows evidence for the facts
the manifest records, without writing, regenerating application code or running
repository commands. It reuses the ownership and managed-doc projection libraries.

## Coverage

The ownership checks inspect only recorded non-seed paths. Missing ownership is reported as
unavailable coverage; current files never establish historical ownership. Seed
contents, unlisted files and user prose outside managed fences are excluded from
comparisons. Targets outside the repository or through unresolvable links are
reported unreadable. The [recorded facts](#recorded-facts) check is separate and
looks only for the existence of evidence.

| Class | Scope | Comparison |
| --- | --- | --- |
| `scaffold` | Manifest shape, agent map and agent guidance fences | Schema validation or current managed render |
| `docs` | Recorded documentation fences | Current managed render |
| `ci` | Recorded workflow files | YAML structure and standard job identity |
| `artifact` | Recorded Makefile | Literal `check` target declaration, including target lists |

CI checks the declared `check` job in `ci.yml`, `workspace` in `build.yml`,
`generated-contracts` in `test.yml`, and `plan` in `deploy.yml`. Other recorded
workflow names must declare a nonempty jobs mapping. Duplicate root/job keys and
unparseable YAML produce findings. YAML is composed into nodes without constructing
Python objects.

These are structural facts. The checker does not validate GitHub Actions semantics,
evaluate conditions, inspect command behavior, compare recipes or claim a workflow
will run. A customized job or recipe body is preserved and never content-diffed.
There is no original generated base to reconstruct; managed regions compare with
the current standard. Broader reconciliation, repair and three-way merging remain
outside this command.

## Recorded facts

Generated docs and `kickstart export backstage` treat the manifest as the
project's machine-readable description, so the report also checks the facts it
records. This part reads seed paths, which the ownership checks above exclude,
and stays narrow: it only asks whether a path exists or a dependency name is
declared. It never compares seed contents, never judges behaviour and never
writes. Facts do not depend on the ownership index, so they are checked for any
valid 3.x or 4.0 manifest, including one without recorded ownership. Legacy
`capabilities.service_extensions.*` values are reported as `extensions.*`.
The reasoning is in [Recorded Fact Evidence](../decisions/recorded-fact-evidence.md).

A recorded value is supported when any one of its accepted evidence items
exists. Paths ending in `/` are directories; other paths are files. Paths that
resolve outside the repository are never followed.

| Fact | Value | Accepted evidence (any one) |
| --- | --- | --- |
| `extensions.database` | `postgres` | dependency `asyncpg`, `psycopg`, `psycopg2`, `psycopg2-binary`, `pg`, `postgres`, `tokio-postgres`, `sqlx`, `github.com/jackc/pgx` or `github.com/lib/pq`; path `src/clients/database.py`, `src/clients/database.rs` or `src/clients/database.ts` |
| `extensions.database` | `sqlite` | dependency `aiosqlite`, `better-sqlite3`, `rusqlite`, `sqlx` or `github.com/mattn/go-sqlite3`; path `src/clients/database.py`, `src/clients/database.rs` or `src/clients/database.ts` |
| `extensions.database` | `mysql` | dependency `asyncmy`, `aiomysql`, `pymysql`, `mysqlclient`, `mysql-connector-python`, `mysql2`, `mysql-async`, `sqlx` or `github.com/go-sql-driver/mysql`; path `src/clients/database.py`, `src/clients/database.rs` or `src/clients/database.ts` |
| `extensions.cache` | `redis` | dependency `redis`, `ioredis` or `github.com/redis/go-redis`; path `src/clients/cache.py`, `src/clients/cache.rs` or `src/clients/cache.ts` |
| `extensions.auth` | `jwt` | dependency `python-jose`, `pyjwt`, `joserfc`, `authlib`, `jsonwebtoken`, `jose` or `github.com/golang-jwt/jwt`; path `src/handler/auth.py`, `src/handler/auth.rs` or `src/handler/auth.ts` |
| `artifacts.image` | `dockerfile` | path `Dockerfile` or `Containerfile` |
| `artifacts.kubernetes` | `helm` | path `helm/`, `infra/helm/` or `charts/` |
| `artifacts.kubernetes` | `kustomize` | path `infra/k8s/` or `k8s/` |
| `artifacts.local` | `compose` | path `compose.yaml`, `compose.yml`, `docker-compose.yaml` or `docker-compose.yml`, at the root or under `infra/docker/` (`infra/docker/compose.yaml`, `infra/docker/compose.yml`, `infra/docker/docker-compose.yaml`, `infra/docker/docker-compose.yml`) |
| `artifacts.package` | `python` | path `pyproject.toml`, `setup.py` or `setup.cfg` |
| `artifacts.package` | `rust` | path `Cargo.toml` |
| `artifacts.package` | `typescript` | path `package.json` |
| `artifacts.static_site` | `vite` | path `vite.config.ts`, `vite.config.js`, `vite.config.mjs` or `vite.config.mts`; dependency `vite` |
| `artifacts.worker` | `wrangler` | path `wrangler.toml`, `wrangler.json`, `wrangler.jsonc` or `infra/cloudflare/workers/`; dependency `wrangler` |
| `artifacts.iac` | `terraform` | path `infra/terraform/` or `terraform/` |
| `artifacts.ci` | `github-actions` | path `.github/workflows/` |
| `execution.platforms` | `kubernetes` | any `artifacts.kubernetes` path: `helm/`, `infra/helm/`, `charts/`, `infra/k8s/` or `k8s/` |
| `execution.platforms` | `cloudflare-workers` | the `artifacts.worker` evidence above |

Dependency names come from every dependency manifest present at the repository
root, not from one file: `pyproject.toml` (`[project]` dependencies and optional
dependencies, `[dependency-groups]` and Poetry dependency tables), each
`requirements*.txt`, `Cargo.toml` (every dependency table, including
target-specific and workspace tables and renamed packages), `package.json`
(dependencies, dev, peer and optional dependencies) and `go.mod` (`require`).
Names compare case-insensitively; Python names treat `-`, `_` and `.` alike,
crate names treat `-` and `_` alike, and Go module paths ignore a trailing
major-version segment such as `/v5`. Features are not read, so `sqlx`, which
serves several databases, supports each `extensions.database` value, as the
shared `src/clients/database.*` paths do.

Each recorded fact gets one status:

- `supported`: at least one accepted item exists; `detail` names what was found.
- `unsupported`: none exists. This is a finding: the report is not in sync and
  the command exits 1.
- `unchecked`: no rule covers the recorded value, or absence cannot be
  established because a dependency manifest is unreadable (invalid UTF-8, TOML
  or JSON) or an evidence path resolves outside the repository. Never a finding.

A value without a rule, such as a hand-written value or one a different
kickstart release records, falls through as `unchecked`. These parts of the
manifest are deliberately not checked:

- `execution.platforms` values `local`, `none` and `static-host`: no file
  distinguishes them.
- `project.*`: identity and layout vocabulary, already rendered into the
  managed docs this report compares.
- `execution.models`: describes the same runtime artifacts as the checked
  `artifacts.*` and `execution.platforms` facts, without a distinct file.
- `provider.targets`: provider use lives inside Terraform or Wrangler content,
  which this check never reads.
- `lifecycle`: commands are behaviour; checking them would mean running them.
- `knowledge_adapter`: external catalog metadata with no required file.
- `composition`: child-project slots that may legitimately be empty.

To clear an unsupported fact, restore the evidence or remove the fact from the
manifest when the project no longer has it. This command changes neither.

## Findings and machine-readable output

Statuses `in-sync` and `presence-only` pass. Findings are:

- `missing`: a recorded managed target is absent.
- `changed`: a managed fence differs from the current render; the diff contains
  only that fence's contents.
- `stale`: a required fence, literal target or standard workflow job is missing,
  malformed or no longer structurally usable.
- `unreadable`: a target is inaccessible, outside the root or invalid UTF-8.

JSON includes `root`, `recorded`, `in_sync`, `seeds_excluded`, `detail`,
`entries` and `facts`. Each entry has `class`, `target`, `status`, `check`, `detail` and
`diff`. Entries follow deterministic recorded-path order. Each fact has `fact`,
`value`, `expected` (the accepted evidence as `{kind, target}` items, empty when
no rule applies), `status` and `detail`. Facts follow manifest order:
extensions, artifacts, then each execution platform. Human output lists the
same facts under `Recorded facts:`. An empty recorded scope
passes; it means only that declared scope passes. It does not establish repository
conformance.

Exit 0 means the recorded scope passes and no recorded fact is unsupported, 1
means findings, an unsupported fact or unavailable ownership coverage, and 2
means no usable repository or manifest. Legacy 3.x manifests and
schema-4 manifests without ownership produce explicit unrecorded reports, never an
inferred index; their recorded facts are still checked. Use the standalone command
when CI requires recorded drift coverage.

## Adoption reuse

`kickstart adopt REPO --check` retains its independent conformance checks and adds
the same drift report when a valid manifest is present. JSON adds a `drift` field:
`null` without a usable manifest, otherwise the standalone report's payload.
Recorded drift findings make `complete` false and exit 1 even if the achieved and
claimed conformance levels are both `managed`.

For compatibility, unrecorded ownership does not fail adoption's conformance
result; its nested drift report explicitly shows unavailable coverage. An
unsupported recorded fact still makes `complete` false and exits 1, because facts
do not depend on ownership. No-manifest
repositories retain their vendor-neutral conformance path. Conformance may check
standard artifacts outside the recorded drift scope; its presence/fence checks are
distinct from the bounded drift comparison.

`kickstart plan` remains the existing docs-only view, and `plan --ownership`
retains its earlier bounded presence policy. The standalone drift command adds
normalized finding classes and workflow job structure checks.
