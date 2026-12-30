# Lint checks

Run `make lint-tools` once and after pin changes. Run `make lint-all` from the repository root.
Stage new files before checking locally so Git can see them.
The Lint job uses the pull request base or the previous push commit.
Local runs use the remote default branch when available, then the first parent.
Use `LINT_BASE=HEAD^ make lint-all` to replay a single commit. Fetch the base first in shallow clones.

## New code

- jscpd compares production clones with the merge base at five lines and 50 tokens.
  Test trees, fixture directories, dependencies and build output are excluded.
- `package-cycles.sh` also checks `src` as a package. `python-cycles.allow` records the existing dependency between stack and utilities.
- `new_code.py` matches diagnostics by path, rule and source line text, keeping repeated occurrences. A moved line keeps its allowance. Editing that line can require fixing an existing finding.
- complexipy fails new or more complex Python functions above 15.
- Oxlint checks `complexity`.
- Ruff checks `C901`, `PLW1510`, `PLW1514`.

## Time in tests

The MySQL teardown polls a deadline. The lookup test asserts a latency bound.
Only the listed test keys may read the clock or wait. Review new keys explicitly.
Ruff checks DTZ001 across tracked Python. The rejection test deliberately
removes the timezone from a valid timestamp to exercise the invalid input.

## Worker boundary

Runtime files cannot import Alchemy or access global fetch directly.
Cloudflare service and asset bindings remain available. The dependency check
follows transitive imports from the Worker entry point.
The deployment release-link request uses the same ten-second limit as the health probe.

## Updating tools

Update every platform row in `tools.lock` from the same upstream release.
Verify each archive against upstream checksums before changing the recorded SHA-256.
`python3 ci/lint/pins.py` checks coverage and release consistency.
`make lint-tools` verifies the downloaded archive for this machine.
Keep package versions exact, then run `make lint-all` and test a known violation before merging.
