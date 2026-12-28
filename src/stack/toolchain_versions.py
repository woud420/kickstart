"""Single source of truth for toolchain version pins rendered into scaffolds.

Each constant is consumed by Jinja templates via the ``vars`` field of a
``TemplateConfig``. Keeping the pins here means a generated project's
Dockerfile, package manifest, and CI workflow agree on a single version
without having to chase string literals across templates.

Scope: language toolchains only. Base images that are not language
toolchains (cpp's ``gcc:14`` builder, react's ``nginx:1.27-alpine``
runtime) stay pinned in their templates deliberately — nothing else in
those scaffolds has to agree with them, so there is no cross-file drift
for this module to prevent.
"""

from typing import Final

from src.utils.types import TemplateValue


def _next_minor(version: str) -> str:
    """Return the next minor release after a ``major.minor`` version."""
    major, minor = version.split(".")
    return f"{major}.{int(minor) + 1}"


BUN_VERSION: Final[str] = "1.5.0"
TYPESCRIPT_NODE_VERSION: Final[str] = "24"
TYPESCRIPT_NODE_REQUIRES: Final[str] = f">={TYPESCRIPT_NODE_VERSION}.0.0"
OXLINT_CONFIG_VERSION: Final[str] = "0.3.0"
OXLINT_VERSION: Final[str] = "1.99.0"
TSRS_VERSION: Final[str] = "7.1.0-rc.2"
VITEST_VERSION: Final[str] = "5.1.2"
TYPESCRIPT_VERSION: Final[str] = "7.0.2"
TYPESCRIPT_COMPAT_VERSION: Final[str] = "6.0.2"
PYTHON_MATRIX: Final[tuple[str, ...]] = ("3.12", "3.13", "3.14", "3.15")
PYTHON_MIN_VERSION: Final[str] = PYTHON_MATRIX[0]
PYTHON_LATEST_VERSION: Final[str] = PYTHON_MATRIX[-1]
PYTHON_REQUIRES: Final[str] = f">={PYTHON_MIN_VERSION},<{_next_minor(PYTHON_LATEST_VERSION)}"
# The Debian suffix is the release the bare ``<version>-slim`` tag points at.
PYTHON_DOCKER_TAG: Final[str] = f"{PYTHON_LATEST_VERSION}-slim-trixie"
POETRY_VERSION: Final[str] = "2.5.2"
RUST_TOOLCHAIN: Final[str] = "1.100.0"
RUST_DOCKER_TAG: Final[str] = f"{RUST_TOOLCHAIN}-bookworm"
GO_VERSION: Final[str] = "1.26"
# Must provide at least GO_VERSION: generated go.mod requires >= GO_VERSION
# and the builder runs with GOTOOLCHAIN defaulting to local, so a builder
# image older than go.mod breaks every generated Go service container.
GO_DOCKER_TAG: Final[str] = "1.26.2-bookworm"


def toolchain_vars() -> dict[str, TemplateValue]:
    """Return all toolchain version pins as a flat dict for template rendering.

    Templates pick up only the keys they reference; unused keys are ignored
    by Jinja.
    """
    return {
        "bun_version": BUN_VERSION,
        "typescript_node_version": TYPESCRIPT_NODE_VERSION,
        "typescript_node_requires": TYPESCRIPT_NODE_REQUIRES,
        "oxlint_config_version": OXLINT_CONFIG_VERSION,
        "oxlint_version": OXLINT_VERSION,
        "tsrs_version": TSRS_VERSION,
        "vitest_version": VITEST_VERSION,
        "typescript_version": TYPESCRIPT_VERSION,
        "typescript_compat_version": TYPESCRIPT_COMPAT_VERSION,
        "python_docker_tag": PYTHON_DOCKER_TAG,
        "python_matrix": list(PYTHON_MATRIX),
        "python_requires": PYTHON_REQUIRES,
        "python_min_version": PYTHON_MIN_VERSION,
        "poetry_version": POETRY_VERSION,
        "rust_toolchain": RUST_TOOLCHAIN,
        "rust_docker_tag": RUST_DOCKER_TAG,
        "go_version": GO_VERSION,
        "go_docker_tag": GO_DOCKER_TAG,
    }
