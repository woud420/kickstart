#!/usr/bin/env bash
set -euo pipefail

python3 ci/lint/pins.py

actionlint -shellcheck= -pyflakes=

git ls-files -z -- '*.md' | xargs -0 npx --yes markdownlint-cli@0.50.1 --config ci/lint/markdown.json
git ls-files -z -- '*.md' | xargs -0 lychee --offline --include-fragments --no-progress

git ls-files -z -- '*.sh' | xargs -0 -n 1 bash -n
git ls-files -z -- '*.sh' | xargs -0 shellcheck --include=2148,2164,3010,3040,2086
git ls-files -z -- '*.py' | xargs -0 ruff check --isolated --target-version py312 --select DTZ001

(
  cd website
  npx --yes --package=typescript@6.0.3 --package=dependency-cruiser@18.9.1 depcruise --config ../ci/lint/dependency-cruiser.cjs src/index.ts
)

deslop-please --lang python --allow ci/lint/test-clocks.allow --ignore tangle,field-leak,shallow-module,wide-directory,long-file
bash ci/lint/package-cycles.sh
