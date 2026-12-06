# Install Binaries

For package-manager installation and updates, see [Homebrew distribution](homebrew.md).

Release tags publish a prebuilt kickstart binary as a `.tar.gz` archive for:

- `linux-x64`
- `linux-arm64`
- `macos-arm64`

Each platform is built for Python `3.14`. Platforms outside this matrix
(for example Intel macOS) install from source
(`pipx install git+https://github.com/woud420/kickstart`) or from the
wheel attached to each GitHub Release. Do not `pip install kickstart`:
the PyPI name belongs to an unrelated, abandoned 2011 project.

Release wheels and binary archives send telemetry for eligible commands by
default; direct Git source installs do not contain the capture configuration.
`DO_NOT_TRACK=1` or `KICKSTART_TELEMETRY_DISABLED=1` suppresses telemetry for
one process, including the first `kickstart install` (set it before `bash` in
the quick-install pipe), and `kickstart telemetry disable` persists the opt-out.
The [telemetry contract](../contracts/telemetry.md) lists what is sent and when.

## Asset Names

```text
kickstart-linux-x64-py3.14.tar.gz
kickstart-linux-arm64-py3.14.tar.gz
kickstart-macos-arm64-py3.14.tar.gz
```

Releases before `v0.4.1` also shipped `macos-x64` and Python `3.12`/`3.13`
variants using the same naming pattern. Each archive has a matching
`<asset>.tar.gz.sha256` file for integrity checks.

## Quick Install

The repo ships an installer script that picks the right asset, verifies the
checksum, lays out the launcher, and offers to update your shell `PATH`:

```bash
curl -fsSL https://raw.githubusercontent.com/woud420/kickstart/master/scripts/install.sh | bash
```

Recognised environment variables:

| Env var | Matching flag | Default | Purpose |
| --- | --- | --- | --- |
| `KICKSTART_VERSION` | `--version` | latest | Release tag to install |
| `KICKSTART_INSTALL_DIR` | `--target` | `~/.local/bin` | Launcher directory |
| `KICKSTART_APP_ROOT` | `--app-dir` | derived from `--target` | Binary payload directory |
| `KICKSTART_PYTHON_MINOR` | `--python-minor` | `3.14` | Python minor of the archive |
| `KICKSTART_UPDATE_PROFILE` | `--no-path-update` / `--yes` | `prompt` | `prompt`, `yes`, or `no` (skip PATH update) |
| `KICKSTART_ASSUME_YES` | `--yes` | `0` | Set to `1` to accept the PATH prompt non-interactively |
| `KICKSTART_REPO` | (none) | `woud420/kickstart` | `owner/repo` to install from |

Pass `--help` for the same information from the script. `scripts/install.sh`
is attached to every GitHub Release if you want to pin to a tagged copy of
the installer.

## Manual Install

Substitute your platform, Python minor, and version when downloading a
different asset. The `.tar.gz` binary archive format is the supported install
path; pre-`v0.4.0` releases and `v0.4.0` itself ship the older single-file
asset layout and cannot be installed with the flow below — pick a newer tag
from the [Releases page](https://github.com/woud420/kickstart/releases).

```bash
PLATFORM=macos-arm64
PY=3.14
TAG=v<TAG>   # browse https://github.com/woud420/kickstart/releases for tags

curl -L -o "kickstart-${PLATFORM}-py${PY}.tar.gz" \
  "https://github.com/woud420/kickstart/releases/download/${TAG}/kickstart-${PLATFORM}-py${PY}.tar.gz"

# Optional: verify integrity.
curl -L -o "kickstart-${PLATFORM}-py${PY}.tar.gz.sha256" \
  "https://github.com/woud420/kickstart/releases/download/${TAG}/kickstart-${PLATFORM}-py${PY}.tar.gz.sha256"
shasum -a 256 -c "kickstart-${PLATFORM}-py${PY}.tar.gz.sha256"

tar -xzf "kickstart-${PLATFORM}-py${PY}.tar.gz"
```

The archive contains a single top-level directory (named like the asset
without the `.tar.gz` suffix) holding the kickstart launcher and its onedir
payload. Use kickstart's own installer to copy the payload into a stable
directory and expose the launcher on `PATH`:

```bash
./kickstart-macos-arm64-py3.14/kickstart install --update-path
# Drops a symlink at ~/.local/bin/kickstart pointing into
# ~/.local/share/kickstart/current/kickstart and edits the appropriate
# shell rc file (~/.zshrc, ~/.bash_profile, or ~/.config/fish/config.fish).

# Custom locations:
./kickstart-macos-arm64-py3.14/kickstart install \
  --target /usr/local/bin \
  --app-dir /usr/local/share/kickstart

# Inspect status without modifying anything:
./kickstart-macos-arm64-py3.14/kickstart install --check

# Force an overwrite if the destination already holds a kickstart binary:
./kickstart-macos-arm64-py3.14/kickstart install --force

# Override `$SHELL` detection (use when CI / non-login shells set it oddly):
./kickstart-macos-arm64-py3.14/kickstart install --shell bash   # or zsh, fish
```

If your filesystem doesn't allow symlinks (rare), `kickstart install` falls
back to writing a tiny `#!/bin/sh` wrapper at the target path. The wrapper
behaves identically for users.

## Uninstall

Run the installed copy's own uninstall:

```bash
kickstart uninstall --clean-path
# Custom locations: pass the same --target and --app-dir used to install.
kickstart uninstall --target /usr/local/bin --app-dir /usr/local/share/kickstart --clean-path
```

This removes the launcher (`~/.local/bin/kickstart`), the managed payload
directory (`~/.local/share/kickstart`), and, with `--clean-path`, the managed
PATH block from your shell rc file. It prints `✔ Removed <launcher>` and exits
0.

The installed copy deletes the payload it runs from, so it does every other
step first and removes the payload last; with `--clean-path`, the PATH block
confirmation prints before the removal confirmation. If the removal fails
partway, the command prints `Uninstall failed: <reason>` and exits 1. The
launcher may already be gone by then, so finish with the same command from an
extracted release archive (`./kickstart-<platform>-py3.14/kickstart uninstall
...`).

The Homebrew launcher refuses `kickstart uninstall`; use
`brew uninstall woud420/tap/kickstart` for a Homebrew installation.

## Local Development Entrypoint

The `kickstart` command on `PATH` should resolve to the launcher that
`kickstart install` owns at `~/.local/bin/kickstart` (symlink or `#!/bin/sh`
wrapper), which leads to the active managed payload under
`~/.local/share/kickstart`. `kickstart upgrade` reuses that launcher and app
root on every run and repairs a nested payload (see
[Managed layout repair](#managed-layout-repair)). Treat the payload's internal
path as an implementation detail; inspect it with `kickstart install --check`.
Ad-hoc shims in personal `bin` directories bypass `kickstart upgrade`, go stale
silently, and hide which binary owns the command. Delete them, or reduce them to
a one-line `exec "$HOME/.local/bin/kickstart" "$@"` that cannot drift.

To track the repo instead of a release (maintainer workflow), install the
working copy as a tool so the entrypoint follows local changes:

```bash
uv tool install --editable /path/to/kickstart   # or: pipx install --editable
```

Diagnose the current entrypoint state at any time:

```bash
which -a kickstart        # every match on PATH, in resolution order
kickstart install --check # source, destination, payload dir, PATH status
```

`which -a` showing more than one path, or `install --check` reporting a missing
destination, means a shadowing shim or a stale install — repair with the steps
above.

## Self-Update

Once installed, refresh in place against the newest release:

```bash
kickstart upgrade
```

`kickstart upgrade` discovers the asset matching the running host's platform
and Python minor, verifies its SHA-256 against the published `.sha256` file,
and refreshes the active managed installation through the same installer code
path. It never replaces a managed install from inside its own payload: it
stages the new payload under `$TMPDIR/kickstart-upgrade-*` and activates it from
there. When staging or activation fails it exits non-zero and leaves the
previous installation in place. If the temporary directory is mounted `noexec`,
the staged launcher cannot start; retry with `TMPDIR` pointing at an executable
location. A staging directory left behind by an interrupted run is safe to
delete. Legacy single-file installs (no managed app root) are overwritten in
place.

### Managed layout repair

Upgrading from a release before `v0.4.4` installs the new release at
`<app_root>/current/.kickstart/current/kickstart` behind a symlink at
`<app_root>/current/kickstart`. Run `kickstart upgrade` again: the fixed binary
detects the nested layout and activates a payload at
`<app_root>/current/kickstart`: the newer release when one exists, otherwise a
copy of the running payload staged under `$TMPDIR/kickstart-repair-*`. Afterwards
`realpath "$(command -v kickstart)"` prints that path. Healthy managed,
legacy single-file and wrapper-script installs are left untouched.

`kickstart install --force` run from a nested payload refuses instead of
deleting itself and points at `kickstart upgrade`. The manual fallback is a
fresh install: extract the release archive outside the app root and run
`./kickstart-<platform>-py3.14/kickstart install --force` from there.

`scripts/ci/legacy-layout-smoke.sh` reproduces the nesting with a real old
release and checks that a candidate build repairs it.
