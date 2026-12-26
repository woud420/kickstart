# Scaffold Contract

kickstart generates a stable project map for humans and agents. The goal is not to finish the product architecture; it is to make the starting repo explicit, reviewable, and easy to extend.

## Interface Versus State

The standard interface a generated (or adopted) repository exposes is the vendor-neutral, human-readable artifact set: `AGENTS.md`, the `docs/` skeleton, the Makefile verification targets, and the CI workflow. Humans and agents orient through those artifacts; nothing in the orientation path requires reading `.kickstart/`.

`.kickstart/scaffold.json` is kickstart's machine-readable scaffold state: the record kickstart's own commands read to verify and re-derive what kickstart generated. A repository without it still exposes the standard interface; the manifest is what makes it managed ([adoption tiers](contracts/adoption-tiers.md)).

## Managed Regions

Generated managed docs (`AGENTS.md` and the `docs/` READMEs) are wrapped in ownership fences — `<!-- kickstart:begin <artifact-id> -->` / `<!-- kickstart:end <artifact-id> -->` comment markers, invisible in rendered markdown. kickstart writes only inside its own fences and replaces a fenced block whole when the standard changes, so do not edit inside it; everything outside a fence is user-owned and excluded from comparisons and replacement. [`kickstart plan`](contracts/plan-drift-scope.md) compares the fenced regions with the current standard, and [`kickstart adopt --apply`](contracts/managed-region-rerender.md) replaces them. Rationale and the MDX caveat: [Docs Ownership Fences](decisions/docs-ownership-fences.md). `docs/architecture/README.md` also carries a `## Layout` list below its fence: generation seeds it once, the project keeps it current, and kickstart never checks or rewrites it ([Architecture Map Ownership](decisions/architecture-map-ownership.md)).

## Always Generated

Every project type gets:

- `AGENTS.md`: the Agent Map — orientation, validation commands, skills, and change rules.
- `CLAUDE.md`: thin Claude Code wiring that defers to `AGENTS.md`.
- `.agents/skills/`: repo-local agent skills (one directory per skill with a `SKILL.md`), plus a README stating the format and promotion path; `.claude/skills` is a symlink to it for Claude Code discovery (a plain pointer file on platforms without symlinks).
- `README.md`: project intent and first commands.
- `Makefile` with a canonical `check` target (lint + typecheck + tests) that CI invokes.
- `docs/README.md`: the docs index, which defines each documentation category below and the file naming rules.
- `docs/architecture/`: structure, boundaries, and architecture notes.
- `docs/contracts/`: project-specific public surface. For a service this may be HTTP, env vars, ports, and queues; for a CLI it may be commands, flags, config files, and exit codes; for a library it may be public APIs and package metadata.
- `docs/operations/`: project-specific development, validation, packaging, deployment, and runbook notes.
- `docs/decisions/`: durable architecture and implementation decisions.
- `docs/ideas/`: proposals, experiments, and future directions that are not decisions yet.
- `docs/plans/`: execution plans for accepted work. A plan is a snapshot: once executed it is not updated, and its durable content graduates into `docs/contracts/`, `docs/decisions/`, and `docs/architecture/`.
- `.kickstart/scaffold.json`: kickstart's machine-readable scaffold state (tooling input; not part of the orientation surface).
- `.github/workflows/ci.yml`: per-language GitHub Actions workflow that runs `make check` (lint + typecheck + tests) on push and pull requests. The workflow is emitted for every standalone service, CLI, library, and frontend; system scaffolds emit `build.yml` and `test.yml` at the same path instead, plus `deploy.yml` for every system runtime except `local`. A system member (see below) gets no `.github/` directory: its system root's `test.yml` runs its `make check`.
- `.github/dependabot.yml` configures weekly updates for GitHub Actions and the dependency ecosystems used by the scaffold. You own this file after generation. For a system, add any contained projects you want Dependabot to scan to the root configuration.

This list describes generation guarantees. Adoption checks a smaller, tiered
interface; see [Adoption Tiers](contracts/adoption-tiers.md).

There is no separate root architecture document. `docs/architecture/` is the canonical architecture location.

The repository root holds entry points and build files only. Specifications and plans live under `docs/`: a specification in `docs/contracts/` or `docs/architecture/`, a plan in `docs/plans/`. Generation writes no specification or plan file, and `kickstart adopt --check` reports a root-level `SPEC.md`, `rust-spec.md` or `PLAN-*.md` file ([rule](contracts/adoption-tiers.md#root-level-specification-and-plan-files)).

## Generator provenance

New manifests record the generating CLI release as `generated_by: kickstart@<version>`.
Reading an existing manifest preserves its recorded generator and semantics reference;
it does not relabel the scaffold as generated by the installed CLI. Legacy
manifests without a generator retain the unversioned `kickstart` marker, which does
not establish a generating release.

Fresh generation emits schema 4.0, and readers accept 3.0, 3.1, 3.2 and 4.0 manifests.
[The schema contract](contracts/scaffold-schema-4.md) defines the format;
[manifest migration](contracts/manifest-migration.md) moves 3.x manifests to it and
never stamps unknown history with the installed release. Fresh manifests also record
[per-file ownership](contracts/scaffold-ownership.md); migration does not infer it.

## Option Vocabulary

The [structural schema](contracts/scaffold-4.0.schema.json) is generated from the
typed format; the definitions below explain its vocabulary. Legacy 3.x manifests
link here through a version-pinned `semantics` URL, which the current schema
replaces with versioned `generated_by`.

- `project.kind`: what kickstart generated, for example `service`, `frontend`, `library`, `cli`, or `system`. Workers use the service kind plus the Cloudflare Worker execution model; `worker` remains a legacy 3.x kind.
- `project.language`: normalized generator language for services, Workers, libraries, CLIs and the TypeScript frontend. Systems omit it, including systems with Bun/Turbo workspace tooling; the root does not have an application language. Legacy manifests without this field remain readable with unknown language.
- `project.framework`: selected output-affecting framework: `fastapi` or `minimal` for Python services, `react` for the fixed frontend, and the native CLI framework for CLIs. It is omitted where no framework selection is recorded.
- `project.repo_layout`: how generated projects are arranged: `single-project` for a standalone project, `monorepo` for a system root, or `system-member` for a project created in a system's component slot. The system root is not recorded; it is the nearest enclosing directory whose system manifest lists the member through `composition.child_manifest_globs`. kickstart 0.4.6 and older reject `system-member`.
- `project.architecture`: optional named source layout profile, for example `modular-cli`.
- `project.cli_framework`: compatible CLI orientation field selected by the language profile, for example `clap`, `typer`, or `oclif`. Newly generated CLIs also record the identical value in `project.framework`; the reader rejects conflicting values. Older manifests with only `cli_framework` remain readable without inventing the new field.
- `project.command_root`: optional framework-native command adapter root.
- `project.entrypoint`: optional process entrypoint.
- `project.operation_root`: optional use-case implementation root.
- `project.src_root_files`: optional list of files expected directly under `src/`.
- `execution.models`: which runtime-artifact shape the scaffold generated, for example `container`, `cloudflare-worker`, `static-site`, `cli`, or `library`. `execution` records which runtime-artifact files the scaffold generated, never how code behaves.
- `execution.platforms`: where runtime artifacts are meant to run, for example `local`, `kubernetes`, `cloudflare-workers`, `static-host`, or `none`.
- `artifacts`: emitted files and tool configs, for example `image: dockerfile`, `kubernetes: kustomize`, `kubernetes: helm`, `worker: wrangler`, `iac: terraform`, or `ci: github-actions`.
- `provider.targets`: infrastructure providers targeted by generated IaC or platform config, for example `aws`, `gcp`, or `cloudflare`.
- `extensions`: generated service choices with real code support, for example `{ database: postgres, cache: redis, auth: jwt }`. Legacy 3.x stores these under `capabilities.service_extensions`.
- `composition.workspace_tooling`: system-only root workspace tooling, for example `none` or `bun-turbo`.
- `composition.child_manifest_globs` and `composition.validation`: where a system root finds its contained projects, and what its root lifecycle commands do with them. New systems record that root `make install`, `test`, `check` and `build` run each contained project's target; a manifest that recorded the earlier "System roots validate scaffold files only" sentence keeps it.
- `knowledge_adapter`: external knowledge integration metadata, for example `none`, `obsidian`, `backstage`, or `both`.

Recorded facts are fixed at generation, except the closed list of [amendable facts](contracts/manifest-amendment.md#amendable-facts): when a project stops matching one, `kickstart amend` changes it and the managed regions rendered from it. Do not edit the manifest or a fenced region by hand.

Implemented service extensions are intentionally narrow. Python/FastAPI container services support Postgres, SQLite, MySQL, Redis, and JWT. Rust container services support SQLite, MySQL, Redis, and JWT. TypeScript container services support Postgres, SQLite, MySQL, and JWT. Unsupported combinations fail instead of generating a partial or silent scaffold. See the [SQLite](contracts/sqlite-extension.md), [MySQL](contracts/mysql-extension.md) and [Python Postgres/JWT](contracts/python-postgres-jwt.md) contracts.

`--example` (sample users code for Python/FastAPI container services) is a generation input only: the manifest does not record it.

CLI scaffolds use `project.architecture: modular-cli` and align Rust, Python, and TypeScript around the same agent-facing boundaries: command adapters, config, clients, DTO/model, operations, output, and errors. Language idioms still apply: Rust uses `project.cli_framework: clap` with `project.command_root: src/cli`, Python uses `typer` with `src/cli/commands`, and TypeScript uses `oclif` with `src/commands` and `bin/run.js`.

Systems contain other project kinds and are generated through the `system` command with `project.repo_layout: monorepo`; the `mono` and `monorepo` project types were removed, and `kickstart create` points at `system` when one is used. A system is language-neutral by default; `--workspace-tooling bun-turbo` also makes the root a Bun/Turbo TypeScript workspace. A system generated with `--runtime local` records `execution.platforms: ["local"]`, only the `local` and `ci` artifacts, and no provider targets. The [Human Guide](human-guide.md) covers the system options.

A service, frontend, library or CLI created in a system's component slot (`apps/*`, `services/*`, `libs/*` or `tools/*` by default) is a system member: its manifest records `project.repo_layout: system-member` and it gets no `.github/` directory ([Human Guide](human-guide.md)). The system root discovers members each time a command runs, so creating one rewrites nothing in the root:

- The root Makefile derives `CHILDREN` from the four slot globs, skipping nested systems. `make install`, `make test`, `make check` and `make build` run that target in each member, after the root's own docs check for `test` and `check`; `build` runs only where the member's manifest lifecycle declares it, and a member without `check` fails the root `check`. `make children` lists the members. `CHILDREN=` runs only the root's own targets; `CHILDREN=services/api` runs one member.
- The root `test.yml` keeps its `generated-contracts` job and adds `discover-children`, which lists members and their recorded `project.language`, and `child-check`, a matrix that sets up that language's toolchain with the same steps and pins as a standalone `ci.yml` and runs `make -C <member> check`. A system without members skips `child-check`. `build.yml` runs the root targets with `CHILDREN=`.

Docker is an image/build artifact. Kubernetes is a runtime platform for containers. Helm and Kustomize are Kubernetes artifact styles. Cloudflare Workers are a Cloudflare runtime platform, not a Docker or Kubernetes container. Cloudflare Containers are reserved for future support, to be modeled separately as Worker-controlled container images.

`--knowledge` controls external adapters only. It does not control whether generated docs exist; docs are part of the baseline scaffold contract.
