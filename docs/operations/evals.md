# Local Evals

One entrypoint runs the suite by tier:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/run_evals.py --tier smoke   # headline bootstrap case
PYTHONPATH=$(pwd) poetry run python scripts/run_evals.py --tier pr      # what CI gates per PR + weight baselines
PYTHONPATH=$(pwd) poetry run python scripts/run_evals.py --tier full    # full matrix + tokens + determinism + website
```

[`scripts/run_evals.py`](../../scripts/run_evals.py) defines `TIERS` and
`_PR_BOOTSTRAP_CASES`, including the bootstrap selection and additional checks
for each tier. CI runs `--tier pr` on every PR, and the `Scheduled Evals`
workflow runs `--tier full` weekly against live toolchains.

The individual evals below are directly runnable for iteration; do not rerun
them after a passing tier already covered the same inputs. Reuse successful
results while generator, template, fixture, toolchain, and dependency inputs are
unchanged. Rerun affected checks after a relevant fix; repeat unchanged clean
runs only to investigate nondeterminism or satisfy a specific eval's repetition
contract. State the completed tier and coverage when reporting results. A claim
of full validation requires the full supported matrix, and releases run the full
tier. Write reports to scratch paths such as `/tmp`; do not commit them.

Run the live Helm contract with a disposable local kind cluster:

```bash
kind create cluster --name kickstart-helm
KICKSTART_TEST_KIND_CLUSTER=kickstart-helm poetry run pytest -q -s tests/integration/services/test_container_service_address.py
kind delete cluster --name kickstart-helm
```

The test builds each image, installs its chart into a unique namespace, waits
for both replicas to become Ready, checks their runtime UID and GID, and
requests both probes and an unknown route through the Kubernetes Service.

## Scaffold Shape

Generate many supported project combinations and verify the generator commands
succeed:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/scaffold_matrix_eval.py \
  --count 500 \
  --seed 6149 \
  --max-components-per-project 15 \
  --max-system-depth 2 \
  --exclude-known-gaps \
  --output-root /tmp/kickstart-scaffold-matrix-supported \
  --report /tmp/kickstart-scaffold-matrix-supported.md
```

Expected result for the supported matrix is zero failed commands.

## Generated Project Validation

Run generated `make test` targets to catch template wiring, dependency, and
toolchain issues:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/generated_make_test_eval.py \
  --output-root /tmp/kickstart-scaffold-matrix-supported \
  --target test \
  --dependency-mode cached \
  --cache-root /tmp/kickstart-eval-cache \
  --report /tmp/kickstart-generated-make-test-supported.md \
  --timeout-seconds 90 \
  --workers 12 \
  --prewarm \
  --prewarm-workers 2 \
  --clean-completed
```

This eval may need network access when dependencies are not already cached.
The dependency cache is a performance tool, not part of generated behavior.
Inventory is based on Makefiles beside `.kickstart/scaffold.json`, so installed
dependencies' unrelated Makefiles do not become extra scaffold targets. An empty
inventory is a usage error. A system root runs as `make <target> CHILDREN=`: its
contained projects are separate inventory entries, so the root runs only its own
checks instead of repeating each child's target alongside that child's own task.

The evaluator groups a generated Bun workspace's root and declared members into
one serial task, including each target's cleanup. Separate workspaces,
standalone packages, nonmembers and nested workspaces keep their own parallel
slots. Runtime and prewarm use the same scheduling policy, within one evaluator
invocation.

The example opts into `--clean-completed` for a large scratch matrix; the default
is false. After a leaf target exits, this removes real local `.venv`,
`node_modules` and `.cache` directories, preserving symlinks, aggregate roots,
shared caches and directories containing recorded source paths. Removal errors
become per-component cleanup warnings, separate from make-test verdicts.

The evaluator writes `<report>.json` alongside the Markdown report. Both retain
one run ID, dates, source revision/dirty state, command, tool versions, dependency
mode, prewarm results and per-component outcomes. Each file is replaced
atomically; the pair is not a cross-file transaction, so verify matching run IDs.
Console totals appear only after both files persist. A run that completes its
report exits **0 even when component targets fail**; inspect `failed`,
`by_reason`, prewarm failures and cleanup warnings.

The `by_reason` classes are execution symptoms matched from each target's
output, not proven root causes, and the report retains only a truncated output
tail. Workspace scheduling prevents overlapping workspace targets; it does not
repair an already damaged dependency store. After an interrupted evaluation,
generate a fresh matrix into a new output root for a clean dependency-tree
comparison.

When reporting this eval, include the date, source, context, pass count, prewarm
results, cleanup warnings and failure classes, and label cache warmth separately
from the generated trees' install state. Do not compress failures into a single
success flag or reuse undated totals.

## Token Savings

Measure the hand-authored boilerplate tokens one short kickstart command
replaces:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/token_savings_eval.py \
  --output-root /tmp/kickstart-token-savings \
  --report /tmp/kickstart-token-savings.md
```

The eval generates the representative scaffolds in its `DEFAULT_CASES`, counts
UTF-8 text content, and estimates tokens at ~4 bytes per token. It reports two
ratios:

- **Full-output ratio (upper bound)**: assumes the agent would retype every
  generated file.
- **App-code ratio**: excludes scaffold metadata (manifest, agent map, docs
  skeleton, CI), approximating a minimal hand-written equivalent.

Both denominators count only the command string, not skill or tool-call
overhead, so treat ratios as comparative rather than absolute. For a truly
minimal script, `uv init`/`cargo new` plus a couple of files is competitive;
the savings are real when the task wants the full production shape (tests, CI,
container, docs, uniform Make verbs). Re-run the eval rather than quoting stale
numbers; pass `--json` for machine-readable results.

## Bootstrap (kickstart-like) Eval

The dogfood standard: kickstart must bootstrap a project shaped like
kickstart itself — a typed, modular CLI with docs, tests, and canonical Make
verbs — that is green with no manual fixes. Each case is generated, audited
against the taste rules (<= 200 lines per source file, <= 3 directory levels below `src/`, no `Any`/`object` in
Python, no `any`/`Object` in TypeScript, no `unwrap()`/`panic!` outside Rust
tests, specific exception types), then verified with the generated project's
own `make check`:

```bash
PYTHONPATH=$(pwd) poetry run python scripts/bootstrap_eval.py \
  --output-root /tmp/kickstart-bootstrap-eval \
  --cache-root /tmp/kickstart-eval-cache \
  --report /tmp/kickstart-bootstrap-eval.md
```

The default bootstrap matrix is the `DEFAULT_CASES` registry in
[`scripts/bootstrap_eval.py`](../../scripts/bootstrap_eval.py). Each record
includes the scaffold arguments that define the case. Use `--cases` to select
a subset. Beyond the taste rules, every
capability declared in `.kickstart/scaffold.json` must be exercised by at
least one generated test (`capability-tests` rule). The eval exits non-zero
when any case fails generation, taste, capability coverage, or `make check`.

Go sources get the file-size and depth audits; TSX sources get the TypeScript
rules. The audits are bounded heuristics that report failures by rule rather
than exempting cases. The weekly workflow installs the Go version from the
generator's toolchain registry.

A supported scaffold without a registered case is not exercised by this gate.
Add new cases to the registry and choose their tier explicitly; keep the fast PR
selection separate from the full weekly matrix.

## Python Toolchain Canary

Generated Python projects pin their toolchain in
[`src/stack/toolchain_versions.py`](../../src/stack/toolchain_versions.py):
`PYTHON_MATRIX` yields the `pyproject.toml` Python bound, the CI matrix, the
mypy and ruff targets, and the Docker tag (its newest entry), and
`POETRY_VERSION` is the Poetry pin in the Dockerfile and CI. Service framework
and extension packages live in
[`src/stack/python_dependencies.py`](../../src/stack/python_dependencies.py).

The `python-toolchain-canary` job in the weekly `Scheduled Evals` workflow
installs the newest released Python (`3.x`) and an unpinned, newest Poetry,
then runs every `python-*` bootstrap case with them. kickstart itself runs on
its pinned Python. `--python` makes each generated project create its
virtualenv on the given interpreter with `poetry env use` before `make check`,
and fails the case when the generated Python bound excludes that interpreter,
instead of letting Poetry fall back to an older Python on `PATH`.

**A red `Scheduled Evals` run is the signal that a pin fell behind.** A new
Python minor fails every Python case until `PYTHON_MATRIX` includes it; a
Poetry release that breaks lock or install fails `make check`. The job also
emits a warning annotation when the newest Python or Poetry differs from the
pins while everything still passes. Update the pins and their dependencies,
then confirm the PR tier and the canary are green.

Replay the canary locally outside `poetry run`, so kickstart's own virtualenv
stays off `PATH`, with the newest Python and Poetry you have:

```bash
POETRY=$(command -v poetry) PYTHONPATH=$(pwd) "$(poetry env info --path)/bin/python" scripts/bootstrap_eval.py \
  --python "$(command -v python3.15)" \
  --cases python-cli-kickstart-like python-lib python-service python-service-sqlite python-service-mysql python-service-example python-service-minimal \
  --output-root /tmp/kickstart-python-canary \
  --cache-root /tmp/kickstart-eval-cache \
  --report /tmp/kickstart-python-canary.md
```

## Scaffold Weight Baselines

`tests/fixtures/scaffold-weight-baselines.json` pins each scaffold's file
count and content bytes. `token_savings_eval.py --check-baselines` fails
when a scaffold's file count changes at all or its bytes drift beyond
±10% of the committed baseline — the regression guard for the
token-efficiency promise, run per PR (tier `pr`) and weekly (tier `full`):

```bash
PYTHONPATH=$(pwd) poetry run python scripts/token_savings_eval.py --check-baselines
PYTHONPATH=$(pwd) poetry run python scripts/token_savings_eval.py --update-baselines  # acknowledge deliberate changes
```

Re-baseline (`--update-baselines`) only for deliberate template changes,
and commit the fixture diff in the same PR as the template change so the
review sees the weight delta.
