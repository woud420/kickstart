<!-- kickstart:begin docs-index -->
# Documentation

Durable project documentation is organized in these categories:

- [Architecture](architecture/README.md) — current code-backed structure, components, boundaries, and data flow.
- [Contracts](contracts/README.md) — current externally observable behavior and compatibility guarantees, including APIs, CLI behavior, configuration, schemas, and file formats.
- [Operations](operations/README.md) — development, validation, packaging, deployment, recovery, release, and operational procedures.
- [Decisions](decisions/README.md) — accepted or durably rejected choices, with context, rationale, and consequences.
- [Ideas](ideas/README.md) — unimplemented proposals, experiments, and future directions.
- [Plans](plans/README.md) — execution plans for accepted work; each is a snapshot whose durable content graduates into contracts, decisions, and architecture.

## File names

Use `docs/<category>/<descriptive-topic>.md` with a lowercase kebab-case name and one durable subject per document. Reserve `README.md` for folder orientation. Keep dates, authors, lifecycle words such as `draft`, `final` or `latest`, and version suffixes out of file names; put lifecycle status in the document. Decision numbers are optional.

Specifications and plans live here, not at the repository root, which holds entry points and build files only: a specification belongs in `contracts/` or `architecture/`, a plan in `plans/`.
<!-- kickstart:end docs-index -->
