"""Validate all platforms before fetching or running a pinned lint tool."""

import re
from pathlib import Path

PLATFORMS = {"Darwin-arm64", "Linux-aarch64", "Linux-x86_64"}
TOOLS = {"actionlint", "deslop-please", "lychee", "shellcheck"}


def check_lock() -> None:
    expected = {(tool, platform) for tool in TOOLS for platform in PLATFORMS}
    releases: dict[str, str] = {}
    for line in Path("ci/lint/tools.lock").read_text(encoding="utf-8").splitlines():
        platform, digest, url, member = line.split()
        tool = Path(member).name
        release = url.rsplit("/", 1)[0]
        if (tool, platform) not in expected or not re.fullmatch("[0-9a-f]{64}", digest):
            raise SystemExit(f"Invalid or duplicate pin for {tool} on {platform}")
        if not release.startswith("https://github.com/") or releases.setdefault(tool, release) != release:
            raise SystemExit(f"Check the release URLs across platforms for {tool}")
        expected.remove((tool, platform))
    if expected:
        raise SystemExit(f"Missing lint pins: {sorted(expected)}")


if __name__ == "__main__":
    check_lock()
