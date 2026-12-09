# Contributing

kickstart should stay small, typed, and easy to inspect.

## Principles

The change rules and source map are in [`AGENTS.md`](../AGENTS.md). Also:

- Keep defaults minimal. Optional systems should be opt-in.
- Add tests before refactoring weakly covered paths.

## Workflow

1. Run the current tests.
2. Make the smallest source change that solves the problem.
3. Run the same tests again.
4. For generator changes, compare generated output before and after.
5. Commit source and test changes intentionally.

## Updating committed golden fixtures

The TypeScript Cloudflare Worker scaffold has a committed golden fixture at:

- `tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker`
- validated by `tests/integration/scaffolds/test_scaffold_golden.py`

When intentional generator changes affect this scaffold — including version bumps, which change `generated_by` inside the fixture's `.kickstart/scaffold.json` — regenerate and review the fixture diff:

```bash
tmpdir=$(mktemp -d)
poetry run kickstart create service hello-worker --lang typescript --runtime cloudflare-workers --root "$tmpdir"

rm -rf tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker
mkdir -p tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker
cp -R "$tmpdir/hello-worker/." tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker/

PYTHONPATH=$(pwd) poetry run pytest tests/integration/scaffolds/test_scaffold_golden.py
```

Keep fixture updates in the same commit as the generator change that required them.

## Test Commands

```bash
make check
```

Run the `deslop-please` scan from the repository root.

```bash
deslop-please --allow .deslop-please.allow
```

The [allowlist](../.deslop-please.allow) records why two tests need real elapsed time.
The scanner matches each exception by lint and fully qualified function name.
A clock in another function still fails the scan. Additional clock calls inside
either listed function share its exception.

Use `make package` to build the wheel/source distribution and `make binary` to build the local kickstart binary (a PyInstaller `--onedir` payload under `dist/kickstart/`).
kickstart supports Python `>=3.12,<3.15`; GitHub Actions tests Python 3.12, 3.13, and 3.14 on Linux and macOS. Release archives and other install paths: [Install Binaries](operations/install-binaries.md).

## Telemetry Changes

The policy, suppressions and closed event schemas live in
[`docs/contracts/telemetry.md`](contracts/telemetry.md). Source-checkout
development, CI, pytest, and evaluation runs are suppressed; do not weaken
those guards to make a test pass.

When changing instrumentation, update the provider-neutral DTO, the exact
property allowlist, privacy tests, public contract, and release smoke coverage
together. Event fields must remain fixed and typed: never pass through names,
paths, raw arguments, environment values, exception text, or generated
content.

## Releases

Follow the [Release Policy](release-policy.md).

## Where To Add Things

- New project directories: `src/generator/planning/layouts.py`
- New template mappings: `src/generator/planning/template_plans.py` or `src/stack/templates.py`
- New stack choices: `src/stack/defaults.py`
- Toolchain pins for generated projects: `src/stack/toolchain_versions.py`
- Generated Python service dependencies: `src/stack/python_dependencies.py`
- New language setup files: `src/generator/planning/language_setup.py`
- New rendered files: `src/templates/`
- System output: `src/generator/monorepo.py` and `src/templates/monorepo/` (historical paths for `system`)

When adding a scaffold option, add generated-output tests for the affected project type before refactoring that path.
