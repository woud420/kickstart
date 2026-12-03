# Agent Guide

Purpose: kickstart generates repeatable project scaffolds so agents do not recreate setup logic from scratch.

## Generation Contract

Inputs:

- project type: `service`, `frontend`, `lib`, `cli`, `system`
- name
- root directory
- language, execution/platform profile, provider target, knowledge adapter, and extension options

Resolved metadata in `.kickstart/scaffold.json`:

- project kind and repository layout
- execution models
- runtime platforms
- emitted artifacts
- provider targets
- system composition metadata, including workspace tooling
- selected capabilities, such as implemented service extensions
- knowledge adapter
- CLI architecture metadata, including `project.architecture`, `project.cli_framework`, `project.command_root`, `project.entrypoint`, `project.operation_root`, and `project.src_root_files`

Outputs:

- directories
- rendered templates
- direct content files
- `AGENTS.md`
- `CLAUDE.md` (thin pointer to `AGENTS.md`)
- `.agents/skills/README.md` and the `.claude/skills` symlink
- `docs/architecture/`
- `docs/contracts/`
- `docs/operations/`
- `docs/decisions/`
- `.kickstart/scaffold.json`
- optional GitHub repository creation

Generated docs and `AGENTS.md` are the orientation interface for humans and agents. `.kickstart/scaffold.json` is kickstart's scaffold state, consumed by kickstart's own commands (`plan`, `drift`, `adopt`, `amend`, `ownership`, `export`) — orientation never requires reading it.

Do not infer unsupported options. Use existing registries and typed plans.

Adoption: `kickstart adopt REPO --check --json` reports two levels
(read-only; exit 0 claimed level satisfied / 1 gaps / 2 usage error):
Level 1 conformant is the vendor-neutral interface without the manifest;
Level 2 managed adds a valid manifest driving fence-managed docs. Tiers
contract: `docs/contracts/adoption-tiers.md`. Generated projects verify
themselves with `make check`; the success output names it.

Scaffold drift: `kickstart drift REPO --json` inspects recorded non-seed ownership,
reports scaffold/docs/CI/artifact classes and missing/changed/stale/unreadable
findings. Its `facts` array checks each recorded `extensions.*`, `artifacts.*`
and `execution.platforms` value for existence-only evidence (a path or a declared
dependency) and marks it supported, unsupported or unchecked; an unsupported fact
is a finding. Exit 0 = recorded scope passes / 1 = findings, unsupported facts or
unavailable ownership / 2 = usage error. `adopt --check` includes the same report,
with recorded findings and unsupported facts affecting its exit status. Contract:
`docs/contracts/scaffold-drift.md`.

Catalog export: `kickstart export backstage REPO` derives catalog-info.yaml
from the manifest (derived fields fenced and refreshed; owner/lifecycle/type
user-owned after first emit). Contract: `docs/contracts/backstage-export.md`.

Docs drift: `kickstart plan REPO --json` re-renders the managed docs
projections from `.kickstart/scaffold.json` and reports per-artifact status
(read-only; exit 0 in sync / 1 findings / 2 usage error). Scope contract:
`docs/contracts/plan-drift-scope.md`.

Per-path ownership: `kickstart ownership PATH... --json [--staged]` resolves each
path to its nearest manifest and reports `managed-region`/`structural`/`seed`/`unmanaged`
with `in-sync`/`drifted`/`not-checked`/`unmanaged` (read-only; exit 0 nothing drifted /
1 drifted / 2 usage error). Check it before committing edits to generated files.
Contract: `docs/contracts/scaffold-ownership.md`.

Standard upgrade: after upgrading kickstart, `kickstart plan REPO` shows what the new standard changes; `kickstart adopt REPO --json` previews the managed regions to re-render (dry run, writes nothing) and `kickstart adopt REPO --apply` writes them (exit 0 nothing left / 1 a managed doc is missing, unfenced, malformed or unreadable and was left alone / 2 usage error, no valid manifest or failed write). It writes only whole fenced regions kickstart owns, plus moving an old fenced architecture Layout list below its fence. Never fix `content-drift` by editing inside a fence. Contract: `docs/contracts/managed-region-rerender.md`.

Fact correction: `kickstart amend REPO (--set FACT=VALUE | --unset FACT) --json` plans a change to one recorded fact (exit 0 ready or no-op / 1 blocked / 2 invalid); rerun with `--apply --expected-sha256 <source_sha256>` to write it. Never hand-edit the manifest or a fenced region. Contract: `docs/contracts/manifest-amendment.md`.

## Source Of Truth

- Public API: `src/api.py`
- kickstart CLI dispatch: `src/cli/`
- Generator specs: `src/generator/specs.py`
- Directory plans: `src/generator/layouts.py`
- Managed docs projections: `src/generator/projections.py`
- Backstage export: `src/generator/backstage_export.py`
- Scaffold contract: `src/generator/scaffold_contract.py`
- System membership: `src/generator/system_membership.py`
- Template plans: `src/generator/template_plans.py`
- Language setup plans: `src/generator/language_setup.py`
- Stack registry: `src/stack/`
- Templates: `src/templates/`

System generation currently lives in `src/generator/monorepo.py` and `src/templates/monorepo/` for historical compatibility. The public concept is still `system`.

Implemented service extensions are intentionally narrow. As of this contract:

- Python/FastAPI container services support `postgres`, `sqlite`, `redis`, and `jwt`. The [SQLite contract](contracts/sqlite-extension.md) defines file storage and explicit transactions.
- Rust container services support `redis` and `jwt`.
- TypeScript container services support `postgres` and `jwt`.

Do not pass unsupported extension options and assume they were generated.

A Python/FastAPI container service starts with only its health route and smoke test; `.env.example` lists exactly the generated `Settings` fields, and no extension adds a setting. `--example` adds sample users code (in-memory `/users` route, service, entities, DTOs and a users migration) and is refused for every other service profile and project type. Do not expect `src/routes/users.py` or `migrations/` without it. The manifest does not record `--example`.

CLI scaffolds are modular by default for Python, Rust, and TypeScript. They expose the same conceptual boundaries in each language: command adapters, `config`, `clients`, `model`, `operations`, `output`, and `error`. Add command parsing through the generated framework: clap for Rust, Typer for Python, and oclif for TypeScript. Product behavior belongs in `src/operations`, not directly inside command adapters.

Generated Python services, libraries, and CLIs declare dependencies only in `pyproject.toml`; there is no `requirements.txt`. Runtime packages belong in the Poetry main group and test or lint tools in the dev group, because service images install the main group only. Their Python range, CI matrix, Docker base image, and Poetry pin come from `src/stack/toolchain_versions.py`; service framework and extension packages come from `src/stack/python_dependencies.py`.

## Defaults

- service language: `python`
- service runtime: `container`
- system provider target: `multi`
- system platform profile: `kubernetes`
- system workspace tooling: `none`
- system knowledge adapter: `none`
- GitHub creation: off
- Helm: off

Use `system` for aggregate repos; the `mono` and `monorepo` aliases were removed (add `--workspace-tooling bun-turbo` for their old Bun + Turbo default). Use `cloudflare-workers` as the canonical Worker runtime spelling.

System platform profiles are `kubernetes`, `cloudflare-workers`, `hybrid` and `local`. Use `--runtime local` for a system that runs with Docker Compose only: it generates no `infra/k8s/`, `infra/terraform/` or `deploy.yml`, and its manifest records `execution.platforms: ["local"]`, artifacts `local` and `ci` only, and no provider targets. It rejects `--helm` and `--cloud aws|gcp|cloudflare`. `--cloud none` is not the same: it only empties `provider.targets` and keeps the profile's Terraform, deploy workflow and platform files. kickstart does not migrate a local system to another profile.

A service, frontend, library or CLI created in a system's component slot (`apps/*`, `services/*`, `libs/*`, `tools/*`, as recorded by the nearest enclosing system manifest's `composition.child_manifest_globs`) is a system member: `kickstart create` says so, the manifest records `project.repo_layout: system-member`, and no `.github/` directory is generated in it. The system root's `make install`, `make test`, `make check` and `make build` run the member's target (build only where its lifecycle declares one), and the root `test.yml` runs its `make check`. Members are discovered when the command runs; nothing in the root is rewritten. `make check CHILDREN=` runs only the root's own checks. A project outside the slots, a system inside another system, and a project in a system whose manifest still records the pre-member validation sentence stay standalone. `--gh` is refused for a member. `adopt --check` accepts a member's CI through its enclosing system root's workflows. The system root's `infra/docker/docker-compose.yml` declares no services until you add one per contained project (build context `../../services/<name>`), and the root has no `dev` target.

Generated docs are baseline output. The `--knowledge` option only controls external metadata such as Obsidian or Backstage files.

## Safe Change Rule

Refactor only for one of two reasons:

- clearer scaffold surface for humans or agents
- risk in a weakly tested behavior path

Before changing a generator path, create or identify generated-output evidence. After changing it, prove the output did not change unless the behavior change is intentional.

## Validation

Use:

```bash
make lint
make typecheck
make tests
make check
```

The supported Python range is `>=3.12,<3.15`. Treat Python 3.12 as the compatibility floor and Python 3.14 as the current stable target.

For generator wiring changes, also use the local evals in [Local Evals](operations/evals.md). Scaffold-shape evals should pass with zero failed commands. Generated-project dependency evals may require network and should be reported with classified failures rather than treated as invisible noise.
