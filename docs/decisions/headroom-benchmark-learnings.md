# Headroom Benchmark Learnings

Date: 2026-06-12

Practices from the [headroom](https://github.com/chopratejas/headroom)
benchmark suite, compared against kickstart's evals
([evals](../operations/evals.md)).

## Adopted

- **Scaffold weight regression baselines.** `scripts/token_savings_eval.py
  --check-baselines` compares each case with the committed
  `tests/fixtures/scaffold-weight-baselines.json` (file count exact, content
  bytes within ±10%); `--update-baselines` acknowledges a deliberate change.
  Token weight is a core promise, and nothing else stopped generated output
  from silently bloating or losing files between releases. It is
  deterministic: no timing, no model in the loop.
- **One tiered eval runner.** `scripts/run_evals.py --tier {smoke,pr,full}`
  runs the existing evals and prints one summary table, so each tier has one
  answer.

## Deferred

- **The cold-start agent evaluation as a benchmark.** It has an LLM in the
  loop, so its numbers are non-deterministic and expensive: useful as a
  release-time study, wrong as a committed pass/fail gate. It stays a
  documented methodology, re-run per release line.
- **Latency benchmarks.** Generation takes about a second and bootstrap cases
  already report `make check` time; budgets on shared-runner wall time would
  mostly measure runner noise.
- **A separate `benchmarks/` tree.** Evals live in `scripts/` with unit tests
  in `tests/unit/scripts/`; one home is enough at this scale.
- **A worst-case suite.** The scaffold matrix eval plays that role for
  generation, and the adversarial CLI cases are pinned as tests.
- **Candidates not taken up:** one published table pairing tokens saved with
  each scaffold's own-check status from the same run, and a committed scenario
  file for the cold-start evaluation prompts so per-release studies stay
  comparable.
