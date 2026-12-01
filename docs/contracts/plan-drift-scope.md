# Plan Command Drift Scope

Checked: 2026-07-15

`kickstart plan REPO [--json]` is the read-only docs-drift frontend. This
contract pins what it covers, what it deliberately defers, and its output
shape, so the broader drift work builds on it instead of forking it.

## Covered

The content-comparison scope follows the registry-rendered markdown projections
(`src/generator/projections.py`, with identities in `managed_artifacts.py`):

- `AGENTS.md`
- `CLAUDE.md`
- `.agents/skills/README.md`
- `docs/contracts/README.md`
- `docs/operations/README.md`
- `docs/decisions/README.md`
- `docs/architecture/README.md`

Each is re-rendered from `.kickstart/scaffold.json` alone, via
`ScaffoldContract.from_manifest` plus the recorded `project.name`
(`managed_docs_projections`), and compared byte-for-byte only inside its named
ownership fence. A manifest without a non-empty `project.name` is a usage error.
`plan --ownership`, `kickstart drift` and the `adopt --check` drift report reuse
the same comparison.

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

Statuses: `in-sync` (clean); `would-create`, `content-drift` (unified diff
attached), `unfenced` (pre-fence scaffold or hand-written file — a structural
fact, content never compared), `malformed-markers`, `unreadable` (all
findings).

Schema 3.2 Worker manifests record `project.language`: TypeScript selects only
the TypeScript Worker docs profile, and Rust selects only the default profile.
Legacy manifests without language still match either profile. An unsupported
explicit Worker language is a target error, rather than an ambiguous fallback.

## Deferred — and to whom

- Full managed-envelope drift (Makefile targets, CI workflows, artifact
  files) and drift classes for co-owned files: the schema-4
  [scaffold drift command](scaffold-drift.md). `plan` is its docs-projection library
  sibling (`src/generator/docs_plan.py`, alongside `adoption.py`), not a fork.
- Re-rendering a drifted fence: `kickstart adopt --apply`. `plan` never writes.
- Inserting fences or the manifest into pre-fence repos: the rest of the adopt
  write path (ENG-11), still undecided.
- Worker profile selection for legacy manifests: it is recovered from explicit
  language; legacy manifests without it remain ambiguous.

## Exit codes and JSON

Exit 0 = every entry clean; 1 = at least one finding; 2 = usage error (no
repository, or no plannable manifest). `--json` emits
`{"root", "in_sync", "entries": [{"artifact", "target", "status", "detail",
"diff", "profile"}]}` — the `adopt --check` report pattern.
