# Plan Command Drift Scope

`kickstart plan REPO [--json]` is the read-only docs-drift check. This
contract pins what it covers, what it deliberately defers, and its output
shape.

## Covered

The content-comparison scope follows the registry-rendered markdown projections
(`src/generator/managed_docs/projections.py`, with identities in `managed_artifacts.py`):

- `AGENTS.md`
- `CLAUDE.md`
- `.agents/skills/README.md`
- `docs/README.md`
- `docs/contracts/README.md`
- `docs/operations/README.md`
- `docs/decisions/README.md`
- `docs/ideas/README.md`
- `docs/plans/README.md`
- `docs/architecture/README.md`

Each is re-rendered from `.kickstart/scaffold.json` alone, via
`ScaffoldContract.from_manifest` plus the recorded `project.name`
(`managed_docs_projections`), and compared byte-for-byte only inside its named
ownership fence. A manifest without a non-empty `project.name` is a usage error.
`plan --ownership`, [`kickstart drift`](scaffold-drift.md) and the
`adopt --check` drift report reuse the same comparison; `drift` also checks
Makefile targets, CI workflows and recorded facts.

Which of these docs are compared follows the manifest's ownership, exactly as
`kickstart adopt` scopes what it writes
([contract](managed-region-rerender.md#what-is-written),
[decision](../decisions/plan-follows-recorded-ownership.md)):

| Manifest | Compared | `not-managed` |
| --- | --- | --- |
| `ownership` map | Docs recorded as managed regions. Also `docs/README.md`, `docs/ideas/README.md` or `docs/plans/README.md` when no record covers its path and nothing is at it: `would-create`, because `adopt --apply` creates it. | Docs recorded as `seed`, and every other unrecorded doc. An explicitly empty map leaves only a missing one of those three to report. |
| No ownership records | Every managed doc except those three, and each of the three while nothing is at its path or its file carries kickstart's fence for it. | Anything else at one of the three paths: another file, a directory or a symlink. |

A `not-managed` doc is the project's own. Its content is never compared and it
does not affect the exit code.

The architecture README's fence holds its title, intro, Selected Capabilities
and Start Here, all derived from the manifest. Its `## Layout` list sits below
the `kickstart:end` marker: generation seeds it once, the project owns and
maintains it, and no kickstart command reads it
([decision](../decisions/architecture-map-ownership.md)). A README generated
before the list moved out of the fence reports `content-drift`;
`kickstart adopt --apply` makes it clean and keeps the list below the fence.

`plan` shows what the current standard changes; `kickstart adopt REPO` previews
the regions that `kickstart adopt REPO --apply` re-renders to match it
([contract](managed-region-rerender.md)). That is the flow for moving a
repository to a newer kickstart.

Statuses: `in-sync`, `not-managed` (both clean); `would-create`,
`content-drift` (unified diff attached), `unfenced` (pre-fence scaffold or
hand-written file in the compared scope — a structural fact, content never
compared), `malformed-markers`, `unreadable` (all findings). Every finding is
either written by `kickstart adopt REPO --apply` or reported by it as left
for the project.

Schema 3.2 Worker manifests record `project.language`: TypeScript selects only
the TypeScript Worker docs profile, and Rust selects only the default profile.
Legacy manifests without language still match either profile. An unsupported
explicit Worker language is a target error, rather than an ambiguous fallback.

## Deferred

- Inserting fences or the manifest into pre-fence repos: the rest of the adopt
  write path, undecided.
- Worker profile selection for legacy manifests without `project.language`:
  they remain ambiguous.

## Exit codes and JSON

Exit 0 = every entry clean; 1 = at least one finding; 2 = usage error (no
repository, or no plannable manifest). `--json` emits
`{"root", "in_sync", "entries": [{"artifact", "target", "status", "detail",
"diff", "profile"}]}` — the `adopt --check` report pattern.
