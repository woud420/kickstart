---
name: scaffold-evals
description: Run kickstart's scaffold-shape and generated-make-test evals after generator, layout, or template wiring changes, and report results by failure class.
---

# Scaffold Evals

## Workflow

Run one tiered entrypoint for the scope being verified:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/run_evals.py --tier pr    # or smoke / full
```

`smoke` runs the headline bootstrap case, `pr` is what CI gates per PR, and
`full` is what the weekly run and releases use. State the completed tier and
coverage when reporting.

After deliberate template weight changes, re-baseline and commit the fixture
diff with the template change:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/token_savings_eval.py --update-baselines
```

## Overview

Use this skill after changing generators, layouts, template plans, language
setup plans, stack defaults, or templates — anything that alters generated
output. `make check` proves the code is healthy; these evals prove the
generated projects are.

Take each eval's command from `docs/operations/evals.md`, which also explains
how to read its report: Scaffold Shape (expect zero failed commands), Generated
Project Validation, Bootstrap, Token Savings, the Python Toolchain Canary and
the Scaffold Weight Baselines. When a bootstrap case fails, fix the template
and rerun the affected checks.

The individual evals are alternatives for focused iteration, not an additional
checklist after a tier already covered them. Reuse a passing result for
unchanged generator, template, fixture, toolchain, and dependency inputs. After
a relevant fix, rerun the affected checks and the required completion tier.
Repeat an unchanged clean run only when investigating nondeterminism or when a
specific eval requires it.

## Anti-Patterns

- Do not commit reports, generated matrices or caches; write them to scratch
  paths such as `/tmp`.
- Do not compress template-wiring, dependency and toolchain failures into one
  pass/fail number; classify them. Dependency and toolchain
  flakes (for example Bun concurrent-install `EEXIST`) are environment
  issues, not template regressions — say which is which.
- Do not claim validation from a reduced shape sample. A smaller `--count`
  is fine during iteration; run the full supported matrix before completion.

## Validation

Report projects generated, components generated, failed commands, generated
`make test` pass/fail counts, and the failure classes with one example each.
For token savings, report the per-scaffold and aggregate ratios and state the
bytes-per-token heuristic.
