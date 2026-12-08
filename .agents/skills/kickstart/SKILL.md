---
name: kickstart
description: Use the installed kickstart binary whenever an agent is asked to create or scaffold a service, project, frontend, library, CLI, system, or other starter repo.
---

# Kickstart

## Use When

Use the installed `kickstart` binary when asked to create, scaffold, generate, or start a service, frontend, library, CLI, or system repo. Treat the binary as the interface.

## Hot Path

Confirm `kickstart` exists. Read `kickstart create --help` only when syntax is unclear. Generate with an explicit `--root`, then read `AGENTS.md` before extending; orientation never requires reading `.kickstart/scaffold.json`, which is state for kickstart's own commands.

Common patterns:

```bash
kickstart create cli ops-tool --lang rust --root /tmp/kickstart-output
kickstart create service my-api --lang python --root /tmp/kickstart-output
kickstart create system platform --cloud aws --runtime kubernetes --knowledge none --root /tmp/kickstart-output
kickstart create system platform --runtime local --root /tmp/kickstart-output
```

Use `create frontend NAME --root ...` for frontends and `create lib NAME --lang python|rust --root ...` for libraries.

## Rules

- Use `system` for aggregate repos; the `mono` and `monorepo` aliases were removed.
- For a system that runs only with Docker Compose, use `--runtime local`: no Kubernetes, Terraform or deploy workflow. `--cloud none` only removes provider targets and still generates them.
- To add a project to a system, create it in a component slot, for example `--root platform/services` (slots: `apps`, `services`, `libs`, `tools`). kickstart reports it as a system member, generates no `.github/` in it, and the system root's `make check` and `test.yml` run it. `make check CHILDREN=` at the root runs only the root's own checks. A system inside another system stays standalone.
- Use `--gh` only when the user explicitly asks to create a GitHub repository; it is refused for a system member.
- A Python service starts with a health route only. Pass `--example` only when the user wants sample users code (route, service, entities, migration); it works for Python/FastAPI container services and is refused elsewhere.
- A system root's Docker Compose file declares no services; add one per contained project the user wants to run locally.
- Keep generated output separate from unrelated worktrees unless given a destination.
- Do not commit generated projects unless the user explicitly asks.
- If an option is rejected, check the supported syntax and use an equivalent option within the requested scope. Ask only when the alternative changes the requested stack, behavior, destination, or permission boundary.
- Cloudflare Workers are a Worker runtime, not Docker containers.
- Before committing edits to generated docs, run `kickstart ownership --staged PATH...`: `drifted` means an edit landed inside a `kickstart:begin`/`end` fence; move it outside.
- Add CLI commands through the generated framework: clap for Rust, Typer for Python, oclif for TypeScript.
- Put CLI product behavior under `src/operations`; clients under `src/clients`; DTOs under `src/model`; output formatting under `src/output`; exit/error behavior under `src/error`.
- For Rust CLIs, keep `src/main.rs` as the only Rust file directly under `src/`.
- Generated Python projects declare dependencies only in `pyproject.toml`: runtime packages in the Poetry main group, test and lint tools in the dev group (`poetry add --group dev`). Service images install the main group only.
- When a generated project stops matching a recorded fact (for example it removed its JWT auth), run `kickstart amend REPO --unset extensions.auth`, review the diff, then rerun with `--apply`; never hand-edit `.kickstart/scaffold.json` or a fenced region.
- When `kickstart plan` or `kickstart drift` reports `content-drift` on a managed doc (for example after upgrading kickstart), run `kickstart adopt REPO`, review the diff, then rerun with `--apply`. It rewrites kickstart's fenced regions, keeps an old fenced architecture Layout list below the fence, and creates `docs/README.md`, `docs/ideas/README.md` and `docs/plans/README.md` in a repository generated before they existed; a doc it reports missing, unfenced or blocked is left for you.
- Keep the repository root to entry points and build files: put a specification in `docs/contracts/` or `docs/architecture/` and an execution plan in `docs/plans/`. `kickstart adopt REPO --check` fails on a root-level `SPEC.md`, `rust-spec.md` or `PLAN-*.md`.

## Report Back

Report the exact command and output path. Read README/docs only when the next task needs deeper project context.
