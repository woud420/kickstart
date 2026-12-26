# Contracts

This directory collects public and generated contract documentation for the kickstart repo.

- [Scaffold Contract](../scaffold-contract.md): baseline generated files, metadata keys, and option vocabulary.
- [Scaffold Schema 4.0](scaffold-schema-4.md): manifest format, compatibility, and the generated [structural schema](scaffold-4.0.schema.json).
- [Manifest Migration](manifest-migration.md): `kickstart migrate` from schema 3.x to 4.0.
- [Manifest Amendment](manifest-amendment.md): `kickstart amend`, the amendable facts and their values, re-rendered regions, actions and exit codes.
- [Plan Command Drift Scope](plan-drift-scope.md): what `kickstart plan` covers, defers, and emits.
- [Scaffold Drift](scaffold-drift.md): `kickstart drift`, the recorded managed envelope and recorded-fact evidence.
- [Scaffold Ownership](scaffold-ownership.md): persisted per-file ownership, `plan --ownership`, and the per-path `kickstart ownership` lookup.
- [Adoption Tiers](adoption-tiers.md): Level 1 conformant vs Level 2 managed, exit codes, and JSON shape.
- [Managed Region Re-render](managed-region-rerender.md): `kickstart adopt` dry run and `--apply`, what they write, actions, exit codes and JSON.
- [Backstage Export](backstage-export.md): derived/declared/passthrough field classes and re-export semantics.
- [External I/O Export](external-io-export.md): declared partial maps, source citations, and read-only JSON/Markdown export.
- [MySQL Extension](mysql-extension.md): `--database mysql` for Python/FastAPI, Rust and TypeScript container services.
- [Python Postgres and JWT](python-postgres-jwt.md): generated Postgres and JWT helpers for Python/FastAPI container services, and migration ownership.
- [SQLite Extension](sqlite-extension.md): `--database sqlite` for Python/FastAPI, Rust, and TypeScript container services.
- [Pseudonymous CLI Telemetry](telemetry.md): default-on policy, persistent opt-out, identity, closed event allowlists, privacy, and provider boundaries.

Add command, file format, and generated-output compatibility contracts here when they need standalone treatment.
