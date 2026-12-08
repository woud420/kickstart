#!/usr/bin/env bash
#
# Exercise the kickstart install / uninstall lifecycle end-to-end.
#
# Usage: smoke-install.sh KICKSTART_CMD TARGET_DIR [APP_DIR] [RC_FILE]
#
#   KICKSTART_CMD   Whitespace-separated command that invokes kickstart, e.g.
#                   "poetry run kickstart" or "/path/to/kickstart".
#   TARGET_DIR      Directory the launcher will live in.
#   APP_DIR         Optional --app-dir argument. Pass "" to skip.
#   RC_FILE         Optional rc file. When given, --update-path is exercised and
#                   the managed PATH block is asserted to be added then removed,
#                   once by an uninstall run through KICKSTART_CMD and once by
#                   the installed copy uninstalling itself.
#
# Behavior: prints progress, exits non-zero on any failure (the script lives in
# both ci.yml::integration-test and release.yml::binary smoke steps).
set -euo pipefail
export KICKSTART_TELEMETRY_DISABLED=1

if [[ $# -lt 2 ]]; then
  echo "usage: $0 KICKSTART_CMD TARGET_DIR [APP_DIR] [RC_FILE]" >&2
  exit 2
fi

KICKSTART_CMD="$1"
TARGET_DIR="$2"
APP_DIR="${3:-}"
RC_FILE="${4:-}"

# Split the kickstart command into argv so subcommands and flags compose cleanly.
read -ra KS <<<"$KICKSTART_CMD"

# Compose --app-dir args once so each install/uninstall reuses the same value.
APP_ARGS=()
if [[ -n "$APP_DIR" ]]; then
  APP_ARGS+=(--app-dir "$APP_DIR")
fi

# With an rc file, every command names it, so none falls back to the runner's own.
RC_ARGS=()
if [[ -n "$RC_FILE" ]]; then
  RC_ARGS+=(--rc-file "$RC_FILE")
fi

echo "[smoke-install] install --check"
"${KS[@]}" install --target "$TARGET_DIR" "${APP_ARGS[@]}" "${RC_ARGS[@]}" --check

echo "[smoke-install] install --force"
"${KS[@]}" install --target "$TARGET_DIR" "${APP_ARGS[@]}" "${RC_ARGS[@]}" --shell bash --force
test -x "$TARGET_DIR/kickstart"
"$TARGET_DIR/kickstart" version

if [[ -z "$RC_FILE" ]]; then
  echo "[smoke-install] no rc file supplied; skipping --update-path lifecycle"
  exit 0
fi

install_with_path_update() {
  "${KS[@]}" install \
    --target "$TARGET_DIR" \
    "${APP_ARGS[@]}" \
    --rc-file "$RC_FILE" \
    --shell zsh \
    --update-path \
    --force
  grep -q ">>> kickstart install >>>" "$RC_FILE"
  grep -q "$TARGET_DIR" "$RC_FILE"
}

echo "[smoke-install] install --update-path"
install_with_path_update

echo "[smoke-install] uninstall --clean-path"
"${KS[@]}" uninstall \
  --target "$TARGET_DIR" \
  "${APP_ARGS[@]}" \
  --rc-file "$RC_FILE" \
  --shell zsh \
  --clean-path
test ! -e "$TARGET_DIR/kickstart"
if grep -q ">>> kickstart install >>>" "$RC_FILE"; then
  echo "[smoke-install] expected managed block to be removed" >&2
  exit 1
fi

# A standalone install uninstalls itself with the launcher users run. For a
# release binary that deletes the running payload, so the command must finish
# every step, print its confirmation, and exit 0 without a runtime error from
# the deleted bundle on stderr.
echo "[smoke-install] reinstall, then uninstall --clean-path through the installed copy"
install_with_path_update
self_stdout="${RC_FILE}.self-uninstall.stdout"
self_stderr="${RC_FILE}.self-uninstall.stderr"
self_status=0
COLUMNS=4096 "$TARGET_DIR/kickstart" uninstall \
  --target "$TARGET_DIR" \
  "${APP_ARGS[@]}" \
  --rc-file "$RC_FILE" \
  --shell zsh \
  --clean-path >"$self_stdout" 2>"$self_stderr" || self_status=$?
cat "$self_stdout"
if [[ "$self_status" -ne 0 ]]; then
  echo "[smoke-install] installed-copy uninstall exited $self_status" >&2
  cat "$self_stderr" >&2
  exit 1
fi
if [[ -s "$self_stderr" ]]; then
  echo "[smoke-install] installed-copy uninstall wrote to stderr:" >&2
  cat "$self_stderr" >&2
  exit 1
fi
if ! grep -qxF "✔ Removed $TARGET_DIR/kickstart" "$self_stdout"; then
  echo "[smoke-install] installed-copy uninstall did not confirm the removal" >&2
  exit 1
fi
test ! -e "$TARGET_DIR/kickstart"
test ! -L "$TARGET_DIR/kickstart"
if [[ -n "$APP_DIR" ]]; then
  test ! -e "$APP_DIR"
fi
if grep -q ">>> kickstart install >>>" "$RC_FILE"; then
  echo "[smoke-install] expected the installed copy to remove the managed block" >&2
  exit 1
fi
rm -f "$self_stdout" "$self_stderr"

echo "[smoke-install] OK"
