from copy import deepcopy
from unittest.mock import MagicMock, patch

import pytest

from src.api import create_cli, create_frontend, create_lib, create_service, create_system


@patch("src.api.ServiceGenerator")
def test_create_service_basic(mock_service_generator):
    mock_generator_instance = MagicMock()
    mock_service_generator.return_value = mock_generator_instance

    create_service("test-service", "python", True, {"key": "value"})

    mock_service_generator.assert_called_once_with(
        "test-service",
        "python",
        True,
        {"key": "value"},
        helm=False,
        root=None,
        database=None,
        cache=None,
        auth=None,
        framework=None,
        runtime="container",
        example=False,
        route_policy_origin=None,
    )
    mock_generator_instance.create.assert_called_once()


@patch("src.api.ServiceGenerator")
def test_create_service_with_helm_and_root(mock_service_generator):
    mock_generator_instance = MagicMock()
    mock_service_generator.return_value = mock_generator_instance

    create_service("test-service", "rust", False, {"config": "test"}, helm=True, root="/tmp")

    mock_service_generator.assert_called_once_with(
        "test-service",
        "rust",
        False,
        {"config": "test"},
        helm=True,
        root="/tmp",
        database=None,
        cache=None,
        auth=None,
        framework=None,
        runtime="container",
        example=False,
        route_policy_origin=None,
    )
    mock_generator_instance.create.assert_called_once()


def test_create_service_rejects_positional_helm_and_root():
    with patch("src.api.ServiceGenerator") as generator:
        with pytest.raises(TypeError):
            create_service("demo", "go", False, {}, True)
        with pytest.raises(TypeError):
            create_service("demo", "go", False, {}, True, "output")

    generator.assert_not_called()


@pytest.mark.parametrize(
    ("create", "generator_name", "arguments", "root"),
    [
        (create_frontend, "FrontendGenerator", ("test-frontend", False, {"framework": "react"}), None),
        (create_frontend, "FrontendGenerator", ("test-frontend", True, {"config": "test"}), "/custom/path"),
        (create_lib, "LibraryGenerator", ("test-lib", "python", True, {"license": "MIT"}), None),
        (create_lib, "LibraryGenerator", ("test-lib", "rust", False, {"version": "0.1.0"}), "/lib/path"),
        (create_cli, "CLIGenerator", ("test-cli", "go", False, {"description": "A CLI tool"}), None),
        (create_cli, "CLIGenerator", ("test-cli", "rust", True, {"config": "test"}), "/cli/path"),
    ],
    ids=["frontend-default", "frontend-root", "lib-default", "lib-root", "cli-default", "cli-root"],
)
def test_create_forwards_constructor(create, generator_name, arguments, root):
    expected_arguments = deepcopy(arguments)
    with patch(f"src.api.{generator_name}") as generator:
        if root is None:
            create(*arguments)
        else:
            create(*arguments, root=root)

    generator.assert_called_once_with(*expected_arguments, root)
    generator.return_value.create.assert_called_once()


@patch("src.api.SystemGenerator")
def test_create_system_basic(mock_system_generator):
    mock_generator_instance = MagicMock()
    mock_system_generator.return_value = mock_generator_instance

    create_system("test-system", True, {"infrastructure": "k8s"})

    mock_system_generator.assert_called_once_with(
        "test-system",
        True,
        {"infrastructure": "k8s"},
        helm=False,
        root=None,
        cloud="multi",
        knowledge="none",
        runtime="kubernetes",
        workspace_tooling="none",
    )
    mock_generator_instance.create.assert_called_once()


@patch("src.api.SystemGenerator")
def test_create_system_with_helm_and_root(mock_system_generator):
    mock_generator_instance = MagicMock()
    mock_system_generator.return_value = mock_generator_instance

    create_system("test-system", False, {"config": "test"}, helm=True, root="/system/path")

    mock_system_generator.assert_called_once_with(
        "test-system",
        False,
        {"config": "test"},
        helm=True,
        root="/system/path",
        cloud="multi",
        knowledge="none",
        runtime="kubernetes",
        workspace_tooling="none",
    )
    mock_generator_instance.create.assert_called_once()


@patch("src.api.SystemGenerator")
def test_create_system_with_cloud_and_knowledge(mock_system_generator):
    mock_generator_instance = MagicMock()
    mock_system_generator.return_value = mock_generator_instance

    create_system(
        "test-system",
        False,
        {"config": "test"},
        cloud="gcp",
        knowledge="obsidian",
    )

    mock_system_generator.assert_called_once_with(
        "test-system",
        False,
        {"config": "test"},
        helm=False,
        root=None,
        cloud="gcp",
        knowledge="obsidian",
        runtime="kubernetes",
        workspace_tooling="none",
    )
    mock_generator_instance.create.assert_called_once()


@patch("src.api.ServiceGenerator")
def test_create_service_with_runtime(mock_service_generator):
    mock_generator_instance = MagicMock()
    mock_service_generator.return_value = mock_generator_instance

    create_service(
        "edge-api", "typescript", False, {}, runtime="cloudflare-workers", route_policy_origin="https://edge.example.test"
    )

    mock_service_generator.assert_called_once_with(
        "edge-api",
        "typescript",
        False,
        {},
        helm=False,
        root=None,
        database=None,
        cache=None,
        auth=None,
        framework=None,
        runtime="cloudflare-workers",
        example=False,
        route_policy_origin="https://edge.example.test",
    )
    mock_generator_instance.create.assert_called_once()


@patch("src.api.ServiceGenerator")
def test_create_service_forwards_example(mock_service_generator):
    create_service("api", "python", False, {}, example=True)

    assert mock_service_generator.call_args.kwargs["example"] is True
    mock_service_generator.return_value.create.assert_called_once()


@patch("src.api.SystemGenerator")
def test_create_system_with_runtime(mock_system_generator):
    mock_generator_instance = MagicMock()
    mock_system_generator.return_value = mock_generator_instance

    create_system("edge-stack", False, {}, cloud="cloudflare", runtime="cloudflare-workers")

    mock_system_generator.assert_called_once_with(
        "edge-stack",
        False,
        {},
        helm=False,
        root=None,
        cloud="cloudflare",
        knowledge="none",
        runtime="cloudflare-workers",
        workspace_tooling="none",
    )
    mock_generator_instance.create.assert_called_once()


@pytest.mark.parametrize(
    ("create", "generator_name", "arguments", "error_type", "message"),
    [
        (create_service, "ServiceGenerator", ("test", "python", True, {}), ValueError, "Test error"),
        (create_frontend, "FrontendGenerator", ("test", True, {}), RuntimeError, "Frontend error"),
        (create_lib, "LibraryGenerator", ("test", "python", True, {}), OSError, "File system error"),
        (create_cli, "CLIGenerator", ("test", "go", False, {}), KeyError, "Missing key"),
        (create_system, "SystemGenerator", ("test", True, {}), ImportError, "Module not found"),
    ],
    ids=["service", "frontend", "lib", "cli", "system"],
)
def test_create_generator_error(create, generator_name, arguments, error_type, message):
    with patch(f"src.api.{generator_name}") as generator:
        generator.return_value.create.side_effect = error_type(message)
        with pytest.raises(error_type, match=message):
            create(*arguments)


def test_api_exports():
    """Test that all expected functions are exported in __all__."""
    from src.api import __all__

    expected_exports = [
        "create_service",
        "create_frontend",
        "create_lib",
        "create_cli",
        "create_system",
    ]

    assert set(__all__) == set(expected_exports)
