from src.stack.toolchain_versions import (
    PYTHON_DOCKER_TAG,
    PYTHON_LATEST_VERSION,
    PYTHON_MATRIX,
    PYTHON_MIN_VERSION,
    PYTHON_REQUIRES,
    toolchain_vars,
)


def _minor(version: str) -> int:
    major, minor = version.split(".")
    assert major == "3"
    return int(minor)


def test_python_matrix_is_contiguous_oldest_first() -> None:
    minors = [_minor(version) for version in PYTHON_MATRIX]

    assert minors == list(range(minors[0], minors[0] + len(minors)))


def test_pyproject_bound_and_docker_tag_derive_from_the_matrix() -> None:
    assert (PYTHON_MIN_VERSION, PYTHON_LATEST_VERSION) == (PYTHON_MATRIX[0], PYTHON_MATRIX[-1])
    assert PYTHON_REQUIRES == f">={PYTHON_MATRIX[0]},<3.{_minor(PYTHON_MATRIX[-1]) + 1}"
    assert PYTHON_DOCKER_TAG.startswith(f"{PYTHON_LATEST_VERSION}-slim-")


def test_template_vars_expose_the_python_bound() -> None:
    template_vars = toolchain_vars()

    assert template_vars["python_requires"] == PYTHON_REQUIRES
    assert template_vars["python_min_version"] == PYTHON_MIN_VERSION
    assert template_vars["python_matrix"] == list(PYTHON_MATRIX)
