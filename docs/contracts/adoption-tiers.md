# Adoption Tiers

`kickstart adopt --check [--json]` reports a repository against the scaffold
standard at two levels. A repo is judged at the highest level it claims: no
manifest → judged at Level 1; manifest present → judged at Level 2.

## Level 1 — conformant

The vendor-neutral interface any repo can adopt with any tooling, and the
level the standard evangelizes:

- `AGENTS.md`
- `README.md`
- `Makefile`, which must expose the canonical `check` verb
- `.agents/skills/`
- `docs/architecture/`
- `docs/contracts/`
- `docs/operations/`
- `docs/decisions/`
- `docs/ideas/`
- `docs/plans/`
- `.github/workflows/`

`.kickstart/scaffold.json` is deliberately not part of this level — a repo
without it can be fully conformant (exit 0). Directory checks do not validate
category README content or workflow execution.

The one manifest-aware Level 1 rule: GitHub runs workflows only from the
repository root, so a project whose manifest records
`project.repo_layout: system-member` meets the workflow requirement through the
nearest enclosing system root whose `composition.child_manifest_globs` list it,
and only when that root has a workflow file. The `.github/workflows/` entry then
reports the root's result; a nested workflow in the member does not count. Every
other project, including `single-project` projects generated inside a system
before members existed, still needs its own workflow.

## Level 2 — managed

Level 1 plus kickstart state that makes the repo verifiable and reconcilable:

- a valid `.kickstart/scaffold.json` (parseable, schema-shaped, able to drive
  the docs projections), and
- fence-managed docs: every managed projection target exists with its
  ownership fence (`kickstart plan` statuses `in-sync` or `content-drift`;
  content drift does not change the achieved conformance level).

The manifest is adoption payoff — it enables `kickstart plan`, `drift`, `amend`
and `adopt --apply` — never a precondition for conformance. A managed
repo whose fenced content has drifted from the current standard, for example
after upgrading kickstart, is brought back by `kickstart adopt REPO --apply`
([contract](managed-region-rerender.md)), which re-renders only the fences it
already has. No command promotes Level 1 → Level 2 (insert fences, infer the
manifest).

## Recorded drift

A valid manifest also produces the shared [scaffold drift report](scaffold-drift.md).
Recorded findings make `complete` false and exit 1 independently of the achieved
conformance level. Without ownership, adoption preserves its conformance result
and explicitly reports unavailable drift coverage. Use `kickstart drift` when CI
requires a recorded scope. This check does not infer ownership or write files.

The same report checks each recorded `extensions.*`, `artifacts.*` and
`execution.platforms` value for existence-only evidence. An unsupported fact
makes `complete` false and exits 1 whether or not ownership is recorded, because
facts do not depend on the ownership index.

## Root-level specification and plan files

The standard keeps the repository root to entry points and build files;
specifications and plans live under `docs/`. `adopt --check` reports each entry
directly in the checked directory, other than a directory, whose name is exactly
`SPEC.md` or `rust-spec.md`, or matches `PLAN-*.md`, where `*` matches any
sequence of characters, including none. Names compare case-sensitively, so
`spec.md` and `Plan-v2.md` are not reported. A symlink is reported whatever it
points to. Subdirectories, `docs/` included, are not searched, and no other
name is checked.

A reported file makes `complete` false and exits 1, with or without a manifest,
and does not change the achieved level. Nothing records an exception: a
project that keeps such a file at the root on purpose fails the check until the
file moves, a specification to `docs/contracts/` or `docs/architecture/` and a
plan to `docs/plans/`. `adopt --check` never moves a file, and `plan`, `drift`
and `adopt` without `--check` do not report these files.

## Exit codes and JSON

Exit 0 when the claimed level is fully satisfied, no recorded drift exists, no
recorded fact is unsupported and no root-level specification or plan file is
reported; 1 when recorded drift, an unsupported fact, a root-level specification
or plan file, or any gap exists at the claimed level (including a repo whose
manifest claims managed but whose docs are pre-fence); 2 for usage errors.
Anything occupying the manifest path — including a directory or broken
symlink — counts as a managed claim.
`--json` emits `{"root", "complete", "achieved_level", "claimed_level",
"artifacts": [{"path", "present", "issue", "level"}], "drift", "misplaced"}`, where
`misplaced` lists the reported root-level names in code-point order (empty when
there are none; human output prints each as `move`). Level 2 adds the
manifest status and, when the manifest itself is healthy, one
`managed docs fences` readiness entry naming any unmanaged targets (a broken
manifest is reported as a single gap, not two). For structured per-target
readiness, consume `kickstart plan --json` — adoption deliberately summarizes
it.

Pre-fence scaffolds without recorded ownership report `not fence-managed`
gaps by design. No command inserts a fence: `adopt --apply` reports these docs
`unfenced` and leaves them alone. Recorded `content-drift` on a fenced
managed doc is fixed by `adopt --apply`; the drift detail says so. A
repository generated before `docs/ideas/` or `docs/plans/` joined Level 1
closes that gap with `adopt --apply`
([contract](managed-region-rerender.md#repositories-generated-before-a-doc-joined-the-standard)).

## Recorded ownership scope

For schema-4 manifests with an explicit ownership map, fence readiness checks
only recorded managed regions. Seed and unlisted files remain user-owned and
do not require fences; `kickstart plan` reports them `not-managed`. An
explicitly empty map claims no managed regions.
Manifests without ownership records retain the registered projection fence
check, including the architecture README's fence, for every managed doc except
`docs/README.md`, `docs/ideas/README.md` and `docs/plans/README.md`: kickstart
recorded ownership before it first generated those three, so such a repository
never had them. All Level 1 requirements still apply.

A passing check proves only these bounded checks for the declared scope at the
claimed level. It does not certify the contents of user-owned prose, or prove
that every generated seed remains present, that application behavior matches
metadata, or that a CI job will execute.
