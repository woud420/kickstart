# Pre-commit Ownership Hook

Kickstart-managed docs announce themselves as generated, yet they are meant to be
committed and extended outside their ownership fences. A generic guard that
blocks files whose header marks them as generated cannot tell an in-sync
`AGENTS.md` from a hand edit inside a fence. `kickstart ownership --staged` can: it looks up each
staged path in its nearest `.kickstart/scaffold.json`, across a system's child
projects, and compares managed regions from the git index with the current
standard's render. See the [ownership contract](../contracts/scaffold-ownership.md#per-path-lookup)
for statuses, JSON and exit codes.

## Recipe

Save as `.git/hooks/pre-commit` (or in your `core.hooksPath` directory) and make
it executable. It needs bash and `kickstart` on `PATH`.

```bash
#!/usr/bin/env bash
# Block commits that edit inside a kickstart ownership fence.
# In-sync managed files, seeds and files kickstart does not manage pass.
set -euo pipefail

paths=()
while IFS= read -r -d '' path; do
  paths+=("$path")
done < <(git diff --cached --name-only --no-renames -z)
[ "${#paths[@]}" -gt 0 ] || exit 0

status=0
report=$(kickstart ownership --staged -- "${paths[@]}") || status=$?
case "$status" in
  0) exit 0 ;;
  1)
    printf '%s\n' "$report" >&2
    echo "pre-commit: this commit changes a kickstart-managed region." >&2
    echo "Move the edit outside the kickstart:begin/end fence, or restore the fenced text." >&2
    exit 1
    ;;
  *)
    printf '%s\n' "$report" >&2
    echo "pre-commit: kickstart ownership could not answer (exit $status)." >&2
    exit "$status"
    ;;
esac
```

What it does:

- An unchanged or in-sync managed file such as `AGENTS.md` or
  `docs/architecture/README.md` passes.
- An edit outside a fence passes: text outside fences is project-owned.
- An edit inside a fence is blocked, and the report shows the fenced diff.
- Deleting or renaming away a recorded managed file is blocked, because the
  recorded file is then missing (`--no-renames` lists both sides of a rename).
- Seeds, files no manifest records and directories such as submodule paths pass.
- A manifest that cannot be read or validated stops the commit (exit 2).

`--staged` judges the index, so a partly staged file is checked as it will be
committed; unstaged edits in the working tree do not affect the result.

## Composing with a generic guard

To exempt kickstart-managed files from an existing generated-file check
instead, ask for JSON and keep the paths kickstart vouches for:

```bash
kickstart ownership --staged --json -- "${paths[@]}" | jq -r '.paths[] | select(.status == "in-sync") | .path'
```
