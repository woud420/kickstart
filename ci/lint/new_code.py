"""Run new-code checks against the pull request or push base."""

import json
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

Diagnostic = tuple[str, int, str, str]
Findings = defaultdict[tuple[str, str, str], list[tuple[int, int, str]]]


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).rstrip("\n")


def base_commit() -> str:
    ref = os.getenv("LINT_BASE")
    event = os.getenv("GITHUB_EVENT_NAME")
    if not ref and event in {"pull_request", "merge_group", "push"}:
        payload = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        if event == "pull_request":
            ref = payload["pull_request"]["base"]["sha"]
        elif event == "merge_group":
            ref = payload["merge_group"]["base_sha"]
        else:
            ref = payload["before"]
            if ref == "0" * 40:
                raise SystemExit("Initial push has no baseline. Set LINT_BASE to a known clean commit.")
    if not ref:
        remote = "refs/remotes/origin/master"
        ref = remote if git("for-each-ref", "--format=%(refname)", remote) else "HEAD^"
    return git("merge-base", "--", ref, "HEAD")


def check_clones(base: str) -> None:
    subprocess.run(
        [
            "npx",
            "--yes",
            "jscpd@5.5.0",
            "--baseline-from-ref",
            base,
            "--new-only",
            "--fail-on-new-clones",
            "--min-lines",
            "5",
            "--min-tokens",
            "50",
            "--format",
            "rust,python,javascript,typescript,tsx,jsx,bash",
            "--ignore",
            (
                "**/node_modules/**,**/.tools/**,**/.venv/**,**/.lint-venv/**,**/dist/**,**/target/**,"
                "**/vendor/**,**/fixtures/**,**/tests/**,**/test/**,**/__tests__/**,"
                "**/tests.rs,**/test_*.py,**/*_test.py,**/*.test.*,**/*.spec.*"
            ),
            "--no-tips",
            ".",
        ],
        check=True,
    )


def output(root: Path, *command: str | Path) -> str:
    result = subprocess.run(command, cwd=root, text=True, stdout=subprocess.PIPE, check=False)
    if result.returncode not in (0, 1) or (result.returncode and not result.stdout.strip()):
        raise SystemExit(f"{command[0]} failed to produce diagnostics ({result.returncode})")
    return result.stdout


def snapshot(base: str, target: Path) -> None:
    # Materialize committed sources without switching branches or running checkout hooks.
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "archive", base], stdout=archive, check=True)
        archive.seek(0)
        subprocess.run(["tar", "-xf", "-"], cwd=target, stdin=archive, check=True)


def findings(root: Path, paths: set[str]) -> Findings:
    # Match occurrences by rule, path and source text. Line numbers are for reporting only.
    grouped: Findings = defaultdict(list)
    for path, line, code, message in diagnostics(root, paths):
        source = (root / path).read_text(encoding="utf-8").splitlines()[line - 1].strip()
        score = re.search(r"(?:complexity (?:of |is )?\(?|too complex \()(\d+)", message, re.I)
        value = int(score[1]) if score else 0
        grouped[path, code, source].append((value, line, message))
    return grouped


def compare(base: str) -> None:
    changed = set(git("diff", "--name-only", "--no-renames", "-z", base).split("\0")) - {""}
    if not any(path.endswith((".py", ".ts", ".tsx", ".jsx", ".mjs", ".js")) for path in changed):
        return
    with tempfile.TemporaryDirectory() as folder:
        old = Path(folder).resolve()
        snapshot(base, old)
        before = findings(old, {path for path in changed if (old / path).is_file()})
    after = findings(Path.cwd(), {path for path in changed if Path(path).is_file()})
    errors = []
    for key, entries in after.items():
        path, code, _ = key
        prior = sorted(before[key], reverse=True)
        for index, (score, line, message) in enumerate(sorted(entries, reverse=True)):
            if index >= len(prior) or score > prior[index][0]:
                errors.append(f"{path}:{line} [{code}] {message}")
    if errors:
        raise SystemExit("\n".join(sorted(errors)))


def python_checks(root: Path, paths: set[str]) -> Iterator[Diagnostic]:
    files = sorted("./" + path for path in paths if path.endswith(".py"))
    if not files:
        return
    result = output(
        root,
        "ruff",
        "check",
        "--isolated",
        "--target-version",
        "py312",
        "--preview",
        "--select",
        "C901,PLW1510,PLW1514",
        "--output-format",
        "json",
        *files,
    )
    for item in json.loads(result):
        yield (
            str(Path(item["filename"]).relative_to(root)),
            item["location"]["row"],
            item["code"],
            item["message"],
        )


def complexity(root: Path, paths: set[str]) -> Iterator[Diagnostic]:
    files = sorted(
        "./" + path
        for path in paths
        if path.endswith((".js", ".mjs", ".ts", ".tsx", ".jsx")) and path.startswith("website/")
    )
    if not files:
        return
    result = output(
        root,
        Path.cwd() / "website/node_modules/.bin/oxlint",
        "--disable-nested-config",
        "-c",
        Path.cwd() / "ci/lint/complexity.json",
        "-f",
        "json",
        *files,
    )
    for item in json.loads(result)["diagnostics"]:
        yield str(Path(item["filename"])), item["labels"][0]["span"]["line"], item["code"], item["message"]


def diagnostics(root: Path, paths: set[str]) -> Iterator[Diagnostic]:
    yield from python_checks(root, paths)
    yield from complexity(root, paths)


def main() -> None:
    base = base_commit()
    print(f"Lint baseline: {base}", flush=True)
    check_clones(base)
    report = subprocess.run(
        ["complexipy", "--diff", base, "-mx", "15", "--failed", "."],
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    )
    if report.returncode:
        raise SystemExit(report.stdout or "complexipy failed")
    compare(base)


if __name__ == "__main__":
    main()
