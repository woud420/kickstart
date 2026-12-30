#!/usr/bin/env bash
set -euo pipefail

python3 ci/lint/pins.py

# Install only in this checkout. Each row pins the archive and its binary member.
platform=$(uname -s)-$(uname -m)
dest=ci/lint/.tools
mkdir -p "$dest/bin"
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT
found=false
while read -r target digest url member; do
  [[ "$target" == "$platform" ]] || continue
  found=true
  tool=${member##*/}
  echo "Installing $tool"
  curl -fsSL --retry 3 "$url" -o "$archive"
  printf '%s  %s\n' "$digest" "$archive" | shasum -a 256 -c -
  tar -xzOf "$archive" "$member" > "$dest/bin/$tool"
  chmod +x "$dest/bin/$tool"
done < ci/lint/tools.lock
if ! $found; then
  echo "No pinned binaries for $platform. Install the tools on PATH." >&2
  exit 1
fi

make check-lock
poetry install --no-interaction
# The source audits walk every Python file under ci/, including ignored files.
python3 -m venv .lint-venv
.lint-venv/bin/python -m pip install --disable-pip-version-check ruff==0.17.8 complexipy==7.0.0
