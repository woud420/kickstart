# Decisions

This directory records durable project decisions for kickstart itself.

- [CLI Framework Research](cli-framework-research.md): sourced recommendation for Rust, Python, and TypeScript CLI framework defaults.
- [Architecture Evidence Pilot](architecture-evidence-pilot.md): why graph analysis remains a portable, report-only skill and the repository-local prototype was retired.
- [Docs Ownership Fences](docs-ownership-fences.md): host-format comment markers around managed docs regions, alternatives rejected, and the MDX caveat.
- [Architecture Map Ownership](architecture-map-ownership.md): the architecture README's fence holds only manifest-derived content and is byte-compared; its layout list is seeded below the fence and owned by the project.
- [Kickstart Token Savings Evidence](kickstart-token-savings-evidence.md): measured determinism and token savings for scaffold generation.
- [Headroom Benchmark Learnings](headroom-benchmark-learnings.md): adopt/defer reasoning behind the scaffold-weight baselines and the tiered eval runner.
- [Scaffold Metadata Architecture Review](scaffold-metadata-architecture-review.md): drift-as-reconciliation review of scaffold.json; schema 4.0 roadmap and migration ordering.
- [Recorded Fact Evidence](recorded-fact-evidence.md): why the drift report reads seed paths for existence-only evidence of recorded manifest facts, and the four rules that bound it.
- [Manifest Amendment](manifest-amendment.md): `kickstart amend` changes one recorded fact from a closed list and re-renders only the fenced regions that depend on it; broader reconciliation stays undecided.
- [Managed Region Re-render](managed-region-rerender.md): `kickstart adopt --apply` re-renders whole fenced regions kickstart owns to the current standard, with one named carry-over for the architecture README's old fenced Layout list; the rest of the adopt write path stays undecided.

Use this directory for decisions that should survive beyond a single implementation PR.
