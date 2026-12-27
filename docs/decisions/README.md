# Decisions

This directory records durable project decisions for kickstart itself.

- [CLI Framework Research](cli-framework-research.md): sourced choice of oclif, Typer and clap derive as the default CLI frameworks, with one shared adapter/operations architecture.
- [Architecture Evidence Pilot](architecture-evidence-pilot.md): graph-based architecture evidence stays a portable, report-only skill, and the criteria for reconsidering a GitHub Action.
- [Docs Ownership Fences](docs-ownership-fences.md): host-format comment markers around managed docs regions, alternatives rejected, and the MDX caveat.
- [Architecture Map Ownership](architecture-map-ownership.md): the architecture README's fence holds only manifest-derived content and is byte-compared; its layout list is seeded below the fence and owned by the project.
- [Headroom Benchmark Learnings](headroom-benchmark-learnings.md): why the scaffold-weight baselines and the tiered eval runner were adopted, and what was deferred.
- [Scaffold Metadata Architecture Review](scaffold-metadata-architecture-review.md): kickstart owns the managed envelope, manifest fields pass two gates, capability contracts are rejected, and the reconciliation roadmap's go/no-go is open.
- [Recorded Fact Evidence](recorded-fact-evidence.md): why the drift report reads seed paths for existence-only evidence of recorded manifest facts, and the four rules that bound it.
- [Manifest Amendment](manifest-amendment.md): `kickstart amend` changes one recorded fact from a closed list and re-renders only the fenced regions that depend on it.
- [Managed Region Re-render](managed-region-rerender.md): `kickstart adopt --apply` re-renders whole fenced regions kickstart owns, with one named carry-over for the architecture README's old fenced Layout list.
- [Adopt Creates Docs Added to the Standard](adopt-creates-added-docs.md): `kickstart adopt --apply` creates `docs/README.md`, `docs/ideas/README.md` and `docs/plans/README.md` where no ownership record covers them and nothing is at their path, and records them where the manifest has an ownership map.
- [Plans and Root Placement](plans-and-root-placement.md): the standard adds `docs/plans/` for execution plans whose durable content graduates into contracts, decisions and architecture, keeps the repository root to entry points and build files, and `adopt --check` reports a root-level `SPEC.md`, `rust-spec.md` or `PLAN-*.md`.
- [Plan Follows Recorded Ownership](plan-follows-recorded-ownership.md): `kickstart plan` compares only the docs `kickstart adopt` would re-render or create and reports every other managed doc `not-managed`, so the two commands never disagree about a doc the project owns.
- [Kickstart Self-adoption](kickstart-self-adoption.md): kickstart's own repository is a manually adopted Python CLI whose authored docs are recorded as seeds.
- [TypeScript Lint Runs on Bun](typescript-lint-on-bun.md): why generated TypeScript projects run Oxlint with `bun --bun`.
- [TypeScript Tooling Runs on Bun](typescript-tooling-on-bun.md): generated TypeScript projects need no Node.js, except for `wrangler dev` in Workers.

Use this directory for decisions that should survive beyond a single implementation PR.
