# Contributing

kickstart should stay small, typed, and easy to inspect.

## Principles

- Prefer explicit typed plans over long inline argument lists or dictionaries.
- Keep generators as orchestration, not data dumps.
- Keep defaults minimal. Optional systems should be opt-in.
- Preserve generated output unless the change is intentionally behavioral.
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
- validated by `tests/integration/test_scaffold_golden.py`

When intentional generator changes affect this scaffold — including version bumps, which change the `semantics` URL inside the fixture's `.kickstart/scaffold.json` — regenerate and review the fixture diff:

```bash
tmpdir=$(mktemp -d)
poetry run kickstart create service hello-worker --lang typescript --runtime cloudflare-workers --root "$tmpdir"

rm -rf tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker
mkdir -p tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker
cp -R "$tmpdir/hello-worker/." tests/fixtures/golden/service-hello-worker-typescript-cloudflare-worker/

PYTHONPATH=$(pwd) poetry run pytest tests/integration/test_scaffold_golden.py
```

Keep fixture updates in the same commit as the generator change that required them.

## Test Commands

```bash
make check
```

Use `make package` to build the wheel/source distribution and `make binary` to build the local kickstart binary (a PyInstaller `--onedir` payload under `dist/kickstart/`).
GitHub Actions tests Python 3.12, 3.13, and 3.14 on Linux and macOS, then release builds attach Python 3.14 binary archives (`kickstart-<platform>-py3.14.tar.gz`) for `linux-x64`, `linux-arm64`, and `macos-arm64`. Other platforms install from source or from the wheel attached to each GitHub Release (see [Install Binaries](operations/install-binaries.md)).

## Telemetry Changes

The public policy and closed event schemas live in
[`docs/contracts/telemetry.md`](contracts/telemetry.md). Telemetry is default-on
for eligible configured release commands, with persistent and process-level
opt-outs. Source-checkout development, CI, pytest, and evaluation runs remain
suppressed; do not weaken those guards to make a test pass.

When changing instrumentation, update the provider-neutral DTO, the exact
property allowlist, privacy tests, public contract, and release smoke coverage
together. Event fields must remain fixed and typed: never pass through names,
paths, raw arguments, environment values, exception text, or generated
content.

## Releases

Release tags must be stable semantic versions like `v0.4.1`. The tag must match `[project].version` in `pyproject.toml`, and `pyproject.toml` must agree with the runtime `src/__init__.py:__version__`.

Run `make release-check TAG=v0.4.1` before pushing a release tag.

Use a new patch/minor/major version for behavior or installable output changes. For docs, website copy, tests, or other same-version fixes, prepare and verify the source change first. When publishing is part of the task, retag the current release line after merge so CI updates the existing GitHub Release instead of creating a new version. On reused tags, GitHub Release assets are overwritten. Same-version retags only work while the current version is actually tagged — a merged-but-untagged version bump fails `release-check` on every retag until the pending version ships, so tag pending bumps first.

See [Release Policy](release-policy.md) for the full contract.

## Where To Add Things

- New project directories: `src/generator/layouts.py`
- New template mappings: `src/generator/template_plans.py` or `src/stack/templates.py`
- New stack choices: `src/stack/defaults.py`
- Toolchain pins for generated projects: `src/stack/toolchain_versions.py`
- Generated Python service dependencies: `src/stack/python_dependencies.py`
- New language setup files: `src/generator/language_setup.py`
- New rendered files: `src/templates/`
