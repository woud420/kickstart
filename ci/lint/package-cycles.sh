#!/usr/bin/env bash
set -euo pipefail

# deslop-please treats src/ as a source root. This project imports src itself
# as a package. Mirror tracked working files one level deeper for those edges.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/src"
cp pyproject.toml "$work"
git ls-files -z -- 'src/*.py' | tar -cf - --null -T - | tar -xf - -C "$work/src"
allow="$PWD/ci/lint/python-cycles.allow"
cd "$work"
deslop-please --lang python --allow "$allow" \
  --ignore tangle,field-leak,shallow-module,wide-directory,long-file,time-in-test
