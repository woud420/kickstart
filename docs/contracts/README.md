# Contracts

This directory collects public and generated contract documentation for the kickstart repo.

Current contract references:

- [Scaffold Contract](../scaffold-contract.md): baseline generated files, metadata keys, and option vocabulary.
- [Plan Command Drift Scope](plan-drift-scope.md): what `kickstart plan` covers, defers, and emits.
- [Scaffold Ownership](scaffold-ownership.md): persisted per-file ownership, `plan --ownership`, and the per-path `kickstart ownership` lookup.
- [Manifest Amendment](manifest-amendment.md): `kickstart amend`, the amendable facts and their values, re-rendered regions, actions and exit codes.
- [Adoption Tiers](adoption-tiers.md): Level 1 conformant vs Level 2 managed, exit codes, and JSON shape.
- [Managed Region Re-render](managed-region-rerender.md): `kickstart adopt` dry run and `--apply`, what they write, actions, exit codes and JSON.
- [Backstage Export](backstage-export.md): derived/declared/passthrough field classes and re-export semantics.
- [External I/O Export](external-io-export.md): declared partial maps, source citations, and read-only JSON/Markdown export.
- [Pseudonymous CLI Telemetry](telemetry.md): default-on policy, persistent opt-out, identity, closed event allowlists, privacy, and provider boundaries.
- [Install Binaries](../operations/install-binaries.md): release asset names, install commands, and first-run telemetry controls.
- [Human Guide](../human-guide.md): supported project kinds, languages, runtimes, and CLI options.

Add command, file format, and generated-output compatibility contracts here when they need standalone treatment.
