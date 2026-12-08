# Persisted scaffold ownership

Fresh schema-4 generation records an `ownership` object keyed by safe relative
POSIX paths. Each compact typed tag identifies one generated artifact's scope:

```json
{
  "AGENTS.md": "agent-map",
  "Makefile": "make-check",
  "docs/architecture/README.md": "architecture-readme",
  "src/main.py": "seed"
}
```

| Tags | Classification | Bounded check |
| --- | --- | --- |
| `seed` | Generated once, project-owned | Excluded from inspection |
| `agent-map`, `claude-pointer`, `agents-skills-readme`, `docs-index`, `contracts-readme`, `operations-readme`, `decisions-readme`, `ideas-readme`, `plans-readme`, `architecture-readme` | Managed fenced region | Compare only the named fence with the current standard's render |
| `make-check` | Co-owned structural artifact | Check a simple literal `check` target declaration, including target lists |
| `workflow-presence` | Co-owned structural artifact | Verify file presence, UTF-8 readability and nonempty content |
| `manifest-shape` | Tool-state structural artifact | Validate the manifest's current schema |

The shared `managed_artifacts.py` registry supplies approved paths and fence IDs
to generation, the schema and the consumer; every managed region is
content-compared. The schema rejects unsupported tags, unsafe paths, mismatched
region identities and promotion of application files into managed regions. A tag may be changed to `seed` to exclude
a path from this scoped inspection; removing an entry also removes it from scope. For `docs/README.md`,
`docs/ideas/README.md` and `docs/plans/README.md`, record `seed` rather than removing the entry: `adopt --apply`
creates any of them when the map does not list its path and nothing is there.

## Persistence boundary

The generator builds a typed deterministic plan from successful template/content
write targets and the generated skills link, after language and extension setup.
It does not scan existing files to decide ownership. The final manifest is written
before success or GitHub creation; failure to persist it fails generation.
Generated application code, tests, README prose, deployment configurations and other
outputs outside the declared envelope are seeds. Each project manifest scopes its
own generated artifacts; system roots do not acquire ownership of child projects.

Ownership is optional for older schema-4 manifests. Migration from 3.x leaves it
unrecorded. Current user files, even when fenced, do not establish historical
ownership, generated bases or original-file hashes. No such hashes are persisted.
[`kickstart amend`](manifest-amendment.md) leaves this map unchanged and re-renders only recorded managed regions that depend on the fact it changes; seeds are never written.
[`kickstart adopt --apply`](managed-region-rerender.md) re-renders only recorded managed regions and changes this map only to add an entry for each doc it creates: `docs/README.md`, `docs/ideas/README.md` or `docs/plans/README.md` when the map does not list the path and nothing is there ([decision](../decisions/adopt-creates-added-docs.md)). It never adds this map to a manifest that has none. Seeds and unrecorded files that exist are never written.

## Read-only consumer

```bash
kickstart plan ./repo --ownership
kickstart plan ./repo --ownership --json
```

This mode reads the stored classification and checks only declared non-seed
artifacts. It excludes seed contents, unlisted files and user text outside named
fences from comparisons. Owned targets that resolve outside the project or through
unresolvable links are reported unreadable. Reports include `recorded` and `in_sync`, excluded seed
counts, per-artifact status and fenced diffs where the reference is derivable.
No persisted index produces an explicit `recorded: false` report; files are not
classified retroactively.

Co-owned Makefiles and CI workflows expose structural facts only. Recipe bodies,
workflow job graphs and entire files are not content-diffed. Managed docs compare
against the current standard, using recorded project identity and lifecycle data;
the report does not reconstruct an original generated base. The architecture
README's layout list lies outside its fence and is project-owned, so it is never
compared ([decision](../decisions/architecture-map-ownership.md)).

The default `kickstart plan` is the managed-doc standard check
([scope](plan-drift-scope.md)). `adopt --check` is the conformance interface and
includes the shared drift report when metadata is valid. That report's
recorded-fact check is the one consumer that looks at seeds: it asks only whether
a path exists or a dependency is declared, never compares seed contents, and does
not use this index ([decision](../decisions/recorded-fact-evidence.md)). The
[drift command](scaffold-drift.md) adds normalized finding classes and CI
job-identity checks. This mode keeps the
[fence boundaries](../decisions/docs-ownership-fences.md) and does not reconcile,
repair or three-way merge.

Exit codes: 0 when the recorded scope passes, 1 for findings or unrecorded ownership,
2 for an unusable target or invalid manifest.

## Per-path lookup

```bash
kickstart ownership PATH... [--json] [--staged]
```

`plan --ownership` answers per manifest root. A commit hook holds a list of
paths instead, so this command answers per path. Each path, relative to the
current directory, resolves to its nearest ancestor directory that holds
`.kickstart/scaffold.json`, so one call covers a system and its child projects.
Paths are grouped by manifest and each manifest is inspected once with the same
comparison `plan --ownership` makes. The command never writes.

| Status | Meaning |
| --- | --- |
| `in-sync` | Recorded managed region or structural artifact passes its bounded check (`in-sync` or `presence-only` above) |
| `drifted` | Recorded managed region or structural artifact fails it, including a recorded file that no longer exists |
| `not-checked` | Recorded `seed`: project-owned, never compared |
| `unmanaged` | No manifest encloses the path, the enclosing manifest does not record it, or that manifest records no ownership index |

`--json` emits `{"staged", "in_sync", "paths": [...]}`. Each path entry has
`path` (as given), `manifest` (the nearest enclosing manifest file that answered,
or `null` when none encloses the path), `target` (the path relative to that
manifest's root, or `null`), `classification` (`managed-region`, `structural`,
`seed` or `unmanaged`), `status`, and the underlying `check`, `ownership_status`,
`detail` and `diff` from the ownership inspection, so a hook can say why.

Directory arguments are not expanded. Ownership records files, so a directory,
including a submodule path, reports `unmanaged`; use `plan DIR --ownership` for
a whole project. A missing path that a manifest records as managed is `drifted`;
a missing path that nothing records is `unmanaged`.

`--staged` reads the checked paths and the manifests that enclose them from the
git index instead of the working tree: a hook judges what the commit will
record, even when a file is only partly staged. A staged symbolic link at a
managed path is reported unreadable rather than followed. `--staged` outside a git
work tree is a usage error.

Exit codes: 0 when no path is `drifted` (seed and unmanaged paths are clean),
1 when at least one path is `drifted`, 2 for a usage error: no paths, or an
enclosing manifest that is unreadable or invalid, since the question cannot be
answered. [Pre-commit ownership hook](../operations/pre-commit-hook.md) is the
operator recipe.
