# Agent Map

Purpose: kickstart generates deterministic starter repos for humans and coding agents. Keep the scaffold contract explicit, typed, and easy to review.

## Source Of Truth

- Public API: `src/api.py`
- CLI parsing and dispatch: `src/cli/`
- Explicit export commands: `src/cli/exports.py`; external I/O data/validation: `src/generator/exports/external_io_*.py`
- Generator specs: `src/generator/specs.py`
- Directory plans: `src/generator/planning/layouts.py`
- Managed docs projections: `src/generator/managed_docs/projections.py`
- Ownership fences: `src/generator/managed_docs/markers.py`
- Docs drift plan: `src/generator/inspection/docs_plan.py`
- Persisted ownership plan and bounded inspection: `src/generator/manifest/ownership_plan.py`, `src/generator/inspection/ownership_check.py`
- Per-path ownership lookup for commit hooks (`kickstart ownership`): `src/generator/inspection/ownership_lookup.py`
- Classed scaffold drift and CI structural checks: `src/generator/inspection/drift.py`, `src/generator/inspection/workflow_check.py`
- Recorded-fact evidence rules and their existence-only check: `src/generator/inspection/fact_rules.py`, `src/generator/inspection/fact_check.py`
- Recorded-fact amendment and its guarded writes: `src/cli/amend.py`, `src/generator/changes/manifest_amend.py`, `src/generator/changes/guarded_write.py`
- Managed-region re-render (`adopt` dry run and `--apply`, Layout carry-over): `src/cli/adopt_apply.py`, `src/generator/changes/region_rerender.py`
- Backstage export: `src/generator/exports/backstage_export.py`
- Template plans: `src/generator/planning/template_plans.py`
- Language setup plans: `src/generator/planning/language_setup.py`
- Scaffold metadata: `src/generator/manifest/scaffold_contract.py`
- System membership (projects created inside a system's slots): `src/generator/system_membership.py`
- Stack registry and defaults: `src/stack/`
- Templates: `src/templates/`
- System generator/templates currently use historical `monorepo` file paths.
- Website: `website/`
- Docs: `docs/`
- Changelog: `CHANGELOG.md` (mirrored on the website by `website/src/site/content.ts`)
- Release policy: `docs/release-policy.md`, enforced by `ci/release_policy.py`
- Agent skills: `.agents/skills/` (`.claude/skills` is a symlink to it)
- Agent daemons: `.agents/daemons/`
- Claude Code wiring: the Claude Code section below (`CLAUDE.md` only imports this file)

## Current Model

- Primary project types: `service`, `frontend`, `lib`, `cli`, and `system`.
- `system` is the aggregate repo type. The legacy `mono` and `monorepo` aliases were removed.
- A project created in a system's component slot is a system member (`repo_layout: system-member`, no `.github/`); the system root's make targets and `test.yml` discover and run members when they run.
- Service runtimes are `container` and `cloudflare-workers`.
- Manifest readers accept 3.0, 3.1, 3.2 and 4.0; fresh generation emits 4.0, and older manifests move only through explicit `kickstart migrate`. Schema 4.0 represents Workers as service execution profiles.
- Cloudflare Workers are not Docker containers. Cloudflare Containers are reserved for future support.
- Fresh schema-4 manifests persist per-file ownership. `plan --ownership` inspects recorded fences and structural facts; `kickstart ownership PATH...` answers the same per path across nested manifests; migration leaves historical ownership unrecorded.
- Generated docs and `.kickstart/scaffold.json` are baseline output. `--knowledge` only controls external Obsidian/Backstage metadata.

## Change Rules

- Prefer typed dataclasses and explicit plans over untyped dictionaries.
- Keep generators as orchestration; move repeated data into layouts, template plans, language setup plans, or stack defaults.
- Generators read as: normalize input into a spec, select a stack profile, get directory and template plans, execute the plan, run narrow language/runtime setup.
- Refactor only for human/agent clarity or to address a weakly tested path.
- Do not change generated behavior accidentally. If behavior changes, update tests and say so.
- Do not edit tests just to make a refactor pass.
- Do not commit local reports or scratch files. Proposals and experiments worth keeping go in `docs/ideas/`; execution plans for accepted work go in `docs/plans/`, never at the repository root.

## Validation

Run the aggregate gate once for the source state being verified; it includes lint,
typecheck, and tests. Use individual targets during iteration.

```bash
make check
```

For website changes, also run:

```bash
cd website && bun run check
```

For generator wiring changes, also run the evals in `docs/operations/evals.md` and report both command output and failure classes (see the `scaffold-evals` skill).

Report the files changed, whether behavior changed, test command output, and the generated-output diff when relevant; for release or build changes, also the `make package` and `make binary` results when run locally.

## Releases

Follow `docs/release-policy.md` (see the `cut-release` skill):

- Bump `pyproject.toml` and `src/__init__.py:__version__` together; `make release-check TAG=vX.Y.Z` fails when they disagree.
- Add the release entry to `CHANGELOG.md` and `website/src/site/content.ts`; website tests fail when the current version has no release note.
- Open each `CHANGELOG.md` version section with a one-paragraph summary. `ci/release_notes.py` puts it at the top of the GitHub Release page, and the release job fails without it.
- Keep website release notes to a title, one sentence, and at most three plain-language highlights; the details belong in `CHANGELOG.md`.
- Release tags are stable semver only (`vX.Y.Z`), tagged on `master` after merge.

## Skills

Reusable agent workflows live in `.agents/skills/`, one directory per skill with a `SKILL.md`:

- `kickstart`: scaffold projects with the installed `kickstart` binary.
- `cut-release`: cut, tag, and verify a kickstart release.
- `scaffold-evals`: run the scaffold-shape, generated-`make test`, and token-savings evals and report failure classes.
- `backstage-catalog`: derive `catalog-info.yaml` from `.kickstart/scaffold.json` for Backstage registration.
- `website-update`: update kickstart-cli.org content against the tests that enforce it.

Keep skills agent-neutral and add new ones under `.agents/skills/`.

## Claude Code

`CLAUDE.md` only imports this file. The Claude-specific wiring:

- Skills are discovered through the `.claude/skills` symlink to `.agents/skills/`. Edit skills there, never under `.claude/`. Where symlinks are unsupported (Windows without Developer Mode, `core.symlinks=false`, ZIP exports) the link is a plain file, so read `.agents/skills/` directly.
- Hooks live in `.claude/hooks/` and are registered in `.claude/settings.json`, for example `session-start.sh`, which installs Python and website dependencies in the web sandbox. Hooks have no cross-vendor standard, so they stay under `.claude/`.
