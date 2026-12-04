# Architecture Evidence Pilot

Date: 2026-09-01

## Decision

Architecture-evidence analysis (code-graph snapshots and comparisons, a
bounded behavioral oracle, and a Delphi-inspired agent panel) stays
report-only and portable through the `analyze-graph-evolution` skill.
Kickstart does not keep a repository-local `.github` implementation of it and
adds no GitHub Action, PR commentary, merge gate, or production refactor from
the pilot.

The pilot's held-out signal underperformed matched controls, graph disclosure
produced anchoring without demonstrated accuracy gain, parser coverage omitted
kickstart's `.tpl` templates, and the final topology comparison was not
comparable. Behavior preservation was supported, but usefulness was not.
Supply-chain hardening made the prototype safer; it did not make its signal
actionable or justify its repository-local maintenance cost.

Generic metric, behavioral-evidence, Delphi, evaluation, rendering, and
verification machinery belongs in the portable skillpack. Kickstart owns this
repository-specific decision, its behavioral oracle and boundaries, and any
future thin opt-in integration. Graph topology and risk scores are
observations, not kickstart's architecture authority or proof of quality.

## Criteria to Reconsider a GitHub Action

An experimental Action may be recommended only after a preregistered,
current-schema study demonstrates all of the following:

- matching analyzer, configuration, corpus, evaluator, normalizer, policy, and
  environment digests;
- acceptable coverage of each selected repository's source-of-truth surfaces;
- signal-enriched chronological holdouts outperform matched controls with
  non-zero frozen top-k precision;
- useful adjudicated concerns exceed misses, with anchoring limits declared
  before outcome reveal;
- approximately 30–50 real pull requests across multiple repositories have
  been observed;
- measured operational value justifies the maintenance and supply-chain cost;
- the runner is immutable, secretless, hostile-artifact validated, and remains
  report-only.

PR commentary, merge gates, and refactor authorization each require separate
evidence and approval. A graph score can never compensate for contradicted or
inconclusive behavioral evidence.
