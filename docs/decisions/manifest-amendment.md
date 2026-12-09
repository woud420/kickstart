# Manifest Amendment

Date: 2026-12-01

Status: accepted.

## Decision

`kickstart amend` is the one manifest write outside migration, in the
narrowest form that lets a project keep its recorded facts true. It changes
**one recorded fact** per invocation, chosen from a closed, typed list
(`AMENDABLE_FACTS` in `src/generator/changes/manifest_amend.py`), and writes only
`.kickstart/scaffold.json` and the **whole fenced regions kickstart already
owns** whose render depends on that fact. It plans by default and writes only
with `--apply`. The [command contract](../contracts/manifest-amendment.md)
lists the facts, values, actions and exit codes.

Since [Adopt Creates Docs Added to the Standard](adopt-creates-added-docs.md)
(2026-12-06), `adopt --apply` also writes the manifest, only to add ownership
entries for the docs it creates. `amend` is still the one command outside
migration that changes a recorded fact.

## Why

Nothing else changes a recorded fact after generation: `kickstart migrate`
changes only the schema version, `adopt` never changes a fact, and `plan` and
`drift` are read-only. A service generated with `--auth jwt` that later
replaced that code still recorded `extensions.auth: jwt`. Correcting it meant
editing the JSON by hand, which left the architecture README's fenced Selected
Capabilities section stale, so `kickstart plan` and `kickstart drift` reported
drift the project was not allowed to fix.

Options considered:

- **Keep hand edits.** Rejected. Editing the manifest is unreviewed and
  unvalidated, and editing the fence breaks the
  [fence contract](docs-ownership-fences.md).
- **Add fact overrides to `migrate`.** Rejected. Migration is a schema
  conversion with its own resolution policy; mixing in arbitrary fact changes
  would blur both contracts.
- **A general reconciliation or `adopt` write path** that re-derives the whole
  managed envelope. Rejected here. That is the broader proposal in the
  [scaffold metadata review](scaffold-metadata-architecture-review.md) §6, whose
  go/no-go is still open.
- **One fact, its dependent regions, nothing else.** Chosen. It meets the
  outcome with the mechanisms kickstart already trusts: the schema validator,
  pure projections, fail-closed fences and the guarded replace.

## Consequences

- The [scaffold metadata review](scaffold-metadata-architecture-review.md)
  boundary holds: kickstart owns the managed envelope; whole fenced regions
  are its to replace and everything else goes to the human (§4). `amend` does
  not re-derive the envelope, reconcile co-owned files or touch the Makefile
  or CI workflows.
- Regions that do not depend on the fact keep whatever drift they had; `amend`
  is not a repair command.
- Adding an amendable fact is a registry entry with its rule and tests. It is a
  scope decision made case by case, not something the schema grants.
- Listing generated files that existed only for a removed fact is deferred.
  The generator's extension files are not one typed plan: Python writes them
  through `ExtensionManager` plus package markers whose need depends on the
  other extensions, and Rust and TypeScript write some of theirs inline in the
  generator. A definite list needs those plans consolidated first, so `amend`
  reports no file list rather than a partial one.
