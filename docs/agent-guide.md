# Agent Guide

Purpose: kickstart generates repeatable project scaffolds so agents do not recreate setup logic from scratch.

## Generation Contract

Inputs:

- project type: `service`, `frontend`, `lib`, `cli`, `system`
- name
- root directory
- language, execution/platform profile, provider target, knowledge adapter, and extension options

kickstart records the resolved metadata in `.kickstart/scaffold.json`; the [option vocabulary](scaffold-contract.md#option-vocabulary) defines its fields.

Outputs:

- directories
- rendered templates
- direct content files
- `AGENTS.md`
- `CLAUDE.md` (thin pointer to `AGENTS.md`)
- `.agents/skills/README.md` and the `.claude/skills` symlink
- `docs/README.md` (the docs index)
- `docs/architecture/`
- `docs/contracts/`
- `docs/operations/`
- `docs/decisions/`
- `docs/ideas/`
- `docs/plans/`
- `.kickstart/scaffold.json`
- optional GitHub repository creation

Generated docs and `AGENTS.md` are the orientation interface for humans and agents. `.kickstart/scaffold.json` is kickstart's scaffold state, consumed by kickstart's own commands (`plan`, `drift`, `adopt`, `amend`, `ownership`, `export`) — orientation never requires reading it. Generated projects verify themselves with `make check`; the success output names it.

Do not infer unsupported options. Use existing registries and typed plans.

## Existing Repositories

The [Human Guide](human-guide.md#existing-repos) lists the commands that inspect or update a repository and links each one's contract.

- Never hand-edit the manifest or a fenced region: change a recorded fact with `kickstart amend`, and fix `content-drift` with `kickstart adopt --apply`.
- Check edits to generated files with `kickstart ownership PATH...` before committing them.

## Options

Implemented service extensions are intentionally narrow; the [extension support matrix](scaffold-contract.md#option-vocabulary) lists them. Do not pass unsupported extension options and assume they were generated.

A Python/FastAPI container service starts with only its health route and smoke test; `.env.example` lists exactly the generated `Settings` fields, and no extension adds a setting. `--example` adds sample users code (in-memory `/users` route, service, entities, DTOs and a users migration) and is refused for every other service profile and project type. Do not expect `src/routes/users.py` or `migrations/` without it. The manifest does not record `--example`.

CLI scaffolds are modular by default for Python, Rust, and TypeScript. They expose the same conceptual boundaries in each language: command adapters, `config`, `clients`, `model`, `operations`, `output`, and `error`. Add command parsing through the generated framework: clap for Rust, Typer for Python, and oclif for TypeScript. Product behavior belongs in `src/operations`, not directly inside command adapters.

Generated Python services, libraries, and CLIs declare dependencies only in `pyproject.toml`; there is no `requirements.txt`. Runtime packages belong in the Poetry main group and test or lint tools in the dev group, because service images install the main group only.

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
