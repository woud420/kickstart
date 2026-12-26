from unittest.mock import call, patch

import pytest

from src.generator.managed_docs.projections import architecture_title
from src.generator.manifest.scaffold_contract import ScaffoldArtifacts
from src.generator.planning.language_setup import CPP_MAIN_CONTENT, CPP_ROUTES_HEADER_CONTENT, CPP_USER_HEADER_CONTENT
from src.generator.service import ServiceGenerator
from src.stack.types import HttpProbes, TemplateConfig
from src.utils.errors import ExtensionError, LanguageNotSupportedError, ProjectCreationError


@pytest.fixture
def service_generator():
    return ServiceGenerator("test-service", "python", False, {"key": "value"})


@pytest.fixture(autouse=True)
def mock_scaffold_contract_docs():
    with patch.object(ServiceGenerator, "create_scaffold_contract_docs", return_value=True):
        yield


@patch('src.generator.service.create_repo')
@patch.object(ServiceGenerator, '_create_helm_chart')
@patch.object(ServiceGenerator, '_create_python_structure')
@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'create_architecture_docs')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'init_basic_structure')
@patch.object(ServiceGenerator, 'create_project')
@patch.object(ServiceGenerator, 'log_success')
def test_create_success_python_with_helm_and_gh(
    mock_log_success, mock_create_project, mock_init_basic_structure,
    mock_write_template, mock_create_architecture_docs, mock_write_content,
    mock_create_python_structure, mock_create_helm_chart, mock_create_repo,
    tmp_path
):
    generator = ServiceGenerator("test-service", "python", True, {"key": "value"}, helm=True)
    mock_create_project.return_value = True
    generator.lang_template_dir = tmp_path / "python"
    generator.lang_template_dir.mkdir()

    generator.create()

    mock_create_project.assert_called_once()
    mock_init_basic_structure.assert_called_once_with([
        "src/model", "src/api", "src/routes", "src/handler", "src/clients",
        "src/config",
        "tests/unit/model", "tests/unit/api", "tests/unit/routes",
        "tests/integration/api", "tests/integration/clients",
        "tests/fixtures",
        ".kickstart",
        ".agents/skills",
        "docs/architecture",
        "docs/contracts",
        "docs/operations",
        "docs/decisions",
        "docs/ideas",
        "docs/plans",
    ])

    expected_template_calls = [
        call("README.md", "python/README.md.tpl"),
        call(".gitignore", "python/gitignore.tpl"),
        call("Dockerfile", "python/Dockerfile.tpl"),
        call("Makefile", "python/Makefile.tpl", has_docker=True)
    ]
    mock_write_template.assert_has_calls(expected_template_calls, any_order=True)

    mock_create_architecture_docs.assert_called_once()
    assert architecture_title(mock_create_architecture_docs.call_args.args[1], "test-service") == "test-service Architecture Notes"
    assert [c.args[0] for c in mock_write_content.call_args_list] == [".kickstart/scaffold.json"]
    assert mock_write_content.call_args.kwargs == {"replace": True}
    mock_create_python_structure.assert_called_once()
    mock_create_helm_chart.assert_called_once()
    mock_log_success.assert_called_once_with("Python service 'test-service' created successfully in 'test-service'!")
    mock_create_repo.assert_called_once_with("test-service")


@patch.object(ServiceGenerator, 'execute_create_flow')
def test_create_passes_service_extension_capabilities_to_manifest(mock_execute_create_flow):
    generator = ServiceGenerator(
        "test-service",
        "python",
        False,
        {},
        database="postgres",
        cache="redis",
        auth="jwt",
    )
    mock_execute_create_flow.return_value = True

    generator.create()

    contract = mock_execute_create_flow.call_args.kwargs["scaffold_contract"]
    assert contract.service_extensions.database == "postgres"
    assert contract.service_extensions.cache == "redis"
    assert contract.service_extensions.auth == "jwt"


def test_create_rejects_unsupported_typescript_service_cache_extension():
    language = "typescript"
    generator = ServiceGenerator("test-service", language, False, {}, cache="redis")

    with pytest.raises(ExtensionError, match="cache extension 'redis' is not supported"):
        generator.create()


def test_create_rejects_unsupported_typescript_worker_auth_extension():
    generator = ServiceGenerator("test-service", "typescript", False, {}, runtime="cloudflare-workers", auth="jwt")

    with pytest.raises(ExtensionError, match="auth extension 'jwt' is not supported"):
        generator.create()


@pytest.mark.parametrize(
    ("option", "kwargs"),
    [
        ("database", {"database": "postgres"}),
    ],
)
def test_create_rejects_unsupported_rust_service_extension_categories(option, kwargs):
    generator = ServiceGenerator("test-service", "rust", False, {}, **kwargs)

    with pytest.raises(ExtensionError, match=f"{option} extension '.+' is not supported"):
        generator.create()


@pytest.mark.parametrize(
    ("option", "value", "kwargs"),
    [
        ("database", "mongodb", {"database": "mongodb"}),
        ("cache", "memcached", {"cache": "memcached"}),
        ("auth", "oauth", {"auth": "oauth"}),
    ],
)
def test_create_rejects_unimplemented_service_extension_values(option, value, kwargs):
    generator = ServiceGenerator("test-service", "python", False, {}, **kwargs)

    with pytest.raises(ExtensionError, match=f"{option} extension '{value}' is not implemented"):
        generator.create()


@patch.object(ServiceGenerator, 'create_project')
def test_create_fails_when_create_project_fails(mock_create_project, service_generator):
    mock_create_project.return_value = False

    with pytest.raises(ProjectCreationError, match="was not created"):
        service_generator.create()

    mock_create_project.assert_called_once()


PYTHON_SAMPLE_TEMPLATE_CALLS = [
    call("src/model/__init__.py", "python/core/model/__init__.py.tpl"),
    call("src/model/entities.py", "python/core/model/entities.py.tpl"),
    call("src/model/dto.py", "python/core/model/dto.py.tpl"),
    call("src/model/repository.py", "python/core/model/repository.py.tpl"),
    call("src/api/__init__.py", "python/core/api/__init__.py.tpl"),
    call("src/api/services.py", "python/core/api/services.py.tpl"),
    call("src/routes/users.py", "python/core/routes/users.py.tpl"),
    call("migrations/001_initial.sql", "python/core/migrations/001_initial.sql.tpl"),
]


@patch.object(ServiceGenerator, 'create_directories')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_python_structure(mock_write_content, mock_write_template, mock_create_directories, service_generator):
    service_generator._create_python_structure()

    expected_python_packages = [
        "src", "src/model", "src/api", "src/handler", "src/clients",
        "tests", "tests/unit", "tests/unit/model", "tests/unit/api", "tests/unit/routes",
        "tests/integration", "tests/integration/api", "tests/integration/clients",
        "tests/fixtures"
    ]

    expected_init_calls = [call(f"{package}/__init__.py", "") for package in expected_python_packages]
    mock_write_content.assert_has_calls(expected_init_calls, any_order=True)
    for package in ("src/routes", "src/config"):
        assert call(f"{package}/__init__.py", "") not in mock_write_content.call_args_list

    expected_template_calls = [
        call("src/main.py", "python/core/main.py.tpl", example=False),
        call("src/routes/__init__.py", "python/core/routes/__init__.py.tpl", example=False),
        call("src/routes/health.py", "python/core/routes/health.py.tpl"),
        call("src/config/__init__.py", "python/core/config/__init__.py.tpl"),
        call("src/config/settings.py", "python/core/config/settings.py.tpl"),
        call(".env.example", "python/core/env.example.tpl"),
    ]

    for expected_call in expected_template_calls:
        mock_write_template.assert_any_call(*expected_call.args, **expected_call.kwargs)

    written_templates = [c.args[0] for c in mock_write_template.call_args_list]
    for sample_call in PYTHON_SAMPLE_TEMPLATE_CALLS:
        assert sample_call.args[0] not in written_templates

    written = [c.args[0] for c in (*mock_write_template.call_args_list, *mock_write_content.call_args_list)]
    assert "requirements.txt" not in written

    mock_create_directories.assert_not_called()


@patch.object(ServiceGenerator, 'create_directories')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_python_structure_with_example_writes_sample_users_code(
    mock_write_content, mock_write_template, mock_create_directories
):
    generator = ServiceGenerator("test-service", "python", False, {}, example=True)

    generator._create_python_structure()

    for sample_call in PYTHON_SAMPLE_TEMPLATE_CALLS:
        mock_write_template.assert_any_call(*sample_call.args)
    mock_write_template.assert_any_call("src/main.py", "python/core/main.py.tpl", example=True)
    mock_write_template.assert_any_call("src/routes/__init__.py", "python/core/routes/__init__.py.tpl", example=True)
    for package in ("src/model", "src/api"):
        assert call(f"{package}/__init__.py", "") not in mock_write_content.call_args_list


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_rust_structure(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {})
    generator._create_rust_structure()

    expected_mod_calls = [
        call("src/api/mod.rs", "// Module definitions\n"),
        call("src/model/mod.rs", "// Module definitions\n"),
        call("tests/api/mod.rs", "// Module definitions\n"),
        call("tests/model/mod.rs", "// Module definitions\n")
    ]

    mock_write_content.assert_has_calls(expected_mod_calls, any_order=True)
    main_rs = next(c.args[1] for c in mock_write_content.call_args_list if c.args[0] == "src/main.rs")
    assert '"/healthz"' in main_rs
    mock_write_content.assert_any_call(".env.example", "EXAMPLE_ENV_VAR=value\n")
    mock_write_template.assert_not_called()


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_rust_structure_with_redis_cache(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {}, cache="redis")
    generator._create_rust_structure()

    mock_write_content.assert_any_call("src/clients/mod.rs", "pub mod cache;\n")
    mock_write_content.assert_any_call(
        ".env.example",
        "EXAMPLE_ENV_VAR=value\nREDIS_URL=redis://127.0.0.1:6379/0\n",
    )
    mock_write_template.assert_any_call("src/clients/cache.rs", "rust/extensions/cache/redis.rs.tpl")
    assert generator._profile_extension_vars() == {"Cargo.toml": {"cache": "redis"}}


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_rust_structure_with_jwt_auth(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {}, auth="jwt")
    generator._create_rust_structure()

    mock_write_content.assert_any_call("src/handler/mod.rs", "pub mod auth;\n")
    mock_write_content.assert_any_call(
        ".env.example",
        "EXAMPLE_ENV_VAR=value\nJWT_SECRET=change-me-change-me\nJWT_ISSUER=test-service\n",
    )
    mock_write_template.assert_any_call("src/handler/auth.rs", "rust/extensions/auth/jwt.rs.tpl")
    assert generator._profile_extension_vars() == {"Cargo.toml": {"auth": "jwt"}}


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_rust_structure_with_redis_and_jwt(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {}, cache="redis", auth="jwt")
    generator._create_rust_structure()

    mock_write_content.assert_any_call("src/clients/mod.rs", "pub mod cache;\n")
    mock_write_content.assert_any_call("src/handler/mod.rs", "pub mod auth;\n")
    mock_write_content.assert_any_call(
        ".env.example",
        "EXAMPLE_ENV_VAR=value\n"
        "REDIS_URL=redis://127.0.0.1:6379/0\n"
        "JWT_SECRET=change-me-change-me\n"
        "JWT_ISSUER=test-service\n",
    )
    mock_write_template.assert_any_call("src/clients/cache.rs", "rust/extensions/cache/redis.rs.tpl")
    mock_write_template.assert_any_call("src/handler/auth.rs", "rust/extensions/auth/jwt.rs.tpl")
    assert generator._profile_extension_vars() == {"Cargo.toml": {"cache": "redis", "auth": "jwt"}}


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_rust_structure_with_sqlite_database(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {}, database="sqlite")
    generator._create_rust_structure()

    mock_write_content.assert_any_call("src/clients/mod.rs", "pub mod database;\n")
    mock_write_content.assert_any_call(".env.example", "EXAMPLE_ENV_VAR=value\nSQLITE_PATH=data/app.sqlite3\n")
    written = {c.args[0]: c.args[1] for c in mock_write_template.call_args_list}
    assert written == {
        "src/clients/database.rs": "rust/extensions/sqlite/database.rs.tpl",
        "src/clients/database/tests.rs": "rust/extensions/sqlite/database_tests.rs.tpl",
        "migrations/001_initial.sql": "rust/extensions/sqlite/migration.sql.tpl",
        "docs/operations/sqlite.md": "rust/extensions/sqlite/operations.md.tpl",
        ".dockerignore": "rust/extensions/sqlite/dockerignore.tpl",
    }
    assert generator._profile_extension_vars() == {
        "Cargo.toml": {"database": "sqlite"},
        ".gitignore": {"database": "sqlite"},
    }


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_rust_structure_with_mysql_database(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {}, database="mysql", cache="redis")
    generator._create_rust_structure()

    mock_write_content.assert_any_call("src/clients/mod.rs", "pub mod cache;\npub mod database;\n")
    mock_write_content.assert_any_call(
        ".env.example",
        "EXAMPLE_ENV_VAR=value\nDATABASE_URL=mysql://app:app@127.0.0.1:3306/app\nREDIS_URL=redis://127.0.0.1:6379/0\n",
    )
    written = {c.args[0]: c.args[1] for c in mock_write_template.call_args_list}
    assert written == {
        "src/clients/database.rs": "rust/extensions/mysql/database.rs.tpl",
        "src/clients/database/tests.rs": "rust/extensions/mysql/database_tests.rs.tpl",
        "migrations/001_initial.sql": "rust/extensions/mysql/migration.sql.tpl",
        "docs/operations/mysql.md": "rust/extensions/mysql/operations.md.tpl",
        ".dockerignore": "rust/extensions/mysql/dockerignore.tpl",
        "src/clients/cache.rs": "rust/extensions/cache/redis.rs.tpl",
    }
    assert generator._profile_extension_vars() == {
        "Cargo.toml": {"database": "mysql", "cache": "redis"},
        ".gitignore": {"database": "mysql"},
    }


@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'write_template')
def test_rust_cargo_toml_renders_once_from_profile(mock_write_template, mock_write_content, service_generator):
    generator = ServiceGenerator("test-service", "rust", False, {}, cache="redis")
    generator._create_rust_structure()

    assert "Cargo.toml" not in [c.args[0] for c in mock_write_template.call_args_list]
    profile = generator._with_extension_vars(
        (TemplateConfig("Cargo.toml", "rust/Cargo.toml.tpl"), TemplateConfig("README.md", "rust/README.md.tpl"))
    )
    assert profile == (
        TemplateConfig("Cargo.toml", "rust/Cargo.toml.tpl", {"cache": "redis"}),
        TemplateConfig("README.md", "rust/README.md.tpl"),
    )


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_cpp_structure(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "cpp", False, {})
    generator._create_cpp_structure()

    expected_calls = [
        call("src/api/routes.hpp", CPP_ROUTES_HEADER_CONTENT),
        call("src/model/user.hpp", CPP_USER_HEADER_CONTENT),
        call("src/main.cpp", CPP_MAIN_CONTENT),
    ]

    mock_write_content.assert_has_calls(expected_calls, any_order=True)
    mock_write_content.assert_any_call(".env.example", "EXAMPLE_ENV_VAR=value\n")
    mock_write_template.assert_not_called()


@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'write_content')
def test_create_go_structure(mock_write_content, mock_write_template, service_generator):
    generator = ServiceGenerator("test-service", "go", False, {})
    generator._create_go_structure()

    expected_calls = [
        call("src/api/.gitkeep", ""),
        call("src/model/.gitkeep", ""),
        call("tests/api/.gitkeep", ""),
        call("tests/model/.gitkeep", ""),
    ]

    mock_write_content.assert_has_calls(expected_calls, any_order=True)
    mock_write_content.assert_any_call(".env.example", "EXAMPLE_ENV_VAR=value\n")


@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'write_template')
def test_go_mod_renders_once_from_profile(mock_write_template, mock_write_content, service_generator):
    generator = ServiceGenerator("test-service", "go", False, {})
    generator._create_go_structure()

    assert "go.mod" not in [c.args[0] for c in mock_write_template.call_args_list]
    assert generator._profile_extension_vars() == {}


@patch('src.generator.service.success')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'create_directories')
def test_create_helm_chart(mock_create_directories, mock_write_template, mock_success, tmp_path):
    generator = ServiceGenerator("test-service", "python", False, {})
    generator.project = tmp_path

    generator._create_helm_chart(HttpProbes("/healthz", "/healthz"))

    mock_create_directories.assert_called_once_with(["helm/test-service/templates"])

    expected_template_calls = [
        call("helm/test-service/Chart.yaml", "monorepo/helm/Chart.yaml"),
        call("helm/test-service/values.yaml", "monorepo/helm/values.yaml"),
        call("helm/test-service/templates/deployment.yaml", "monorepo/helm/deployment.yaml"),
        call("helm/test-service/templates/service.yaml", "monorepo/helm/service.yaml"),
        call("helm/test-service/templates/configmap.yaml", "monorepo/helm/configmap.yaml"),
        call("helm/test-service/templates/_helpers.tpl", "monorepo/helm/_helpers.tpl"),
    ]
    mock_write_template.assert_has_calls([
        call(*entry.args, liveness_path="/healthz", readiness_path="/healthz")
        for entry in expected_template_calls
    ], any_order=True)
    mock_success.assert_called_once_with("Helm chart scaffolded")


def test_failed_helm_deployment_write_stops_service_creation(tmp_path, monkeypatch):
    generator = ServiceGenerator("api", "go", True, {}, helm=True, root=str(tmp_path))
    write_template = generator.write_template

    def fail_deployment(target, template, **variables):
        if target == "helm/api/templates/deployment.yaml":
            return False
        return write_template(target, template, **variables)

    monkeypatch.setattr(generator, "write_template", fail_deployment)
    with (
        patch("src.generator.service.create_repo") as create_repo,
        pytest.raises(ProjectCreationError, match="Additional setup failed"),
    ):
        generator.create()

    create_repo.assert_not_called()
    assert (tmp_path / "api/helm/api/Chart.yaml").is_file()
    assert not (tmp_path / "api/helm/api/templates/deployment.yaml").exists()


@patch('src.generator.service.create_repo')
@patch.object(ServiceGenerator, '_create_rust_structure')
@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'create_architecture_docs')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'init_basic_structure')
@patch.object(ServiceGenerator, 'create_project')
@patch.object(ServiceGenerator, 'log_success')
def test_create_with_different_languages(
    mock_log_success, mock_create_project, mock_init_basic_structure,
    mock_write_template, mock_create_architecture_docs, mock_write_content,
    mock_create_rust_structure, mock_create_repo, tmp_path
):
    generator = ServiceGenerator("test-service", "rust", False, {})
    mock_create_project.return_value = True
    generator.lang_template_dir = tmp_path / "rust"
    generator.lang_template_dir.mkdir()

    generator.create()

    mock_create_rust_structure.assert_called_once()
    mock_log_success.assert_called_once_with("Rust service 'test-service' created successfully in 'test-service'!")


@patch.object(ServiceGenerator, '_create_cpp_structure')
@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'create_architecture_docs')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'init_basic_structure')
@patch.object(ServiceGenerator, 'create_project')
@patch.object(ServiceGenerator, 'log_success')
def test_create_cpp_language_selection(
    mock_log_success, mock_create_project, mock_init_basic_structure,
    mock_write_template, mock_create_architecture_docs, mock_write_content,
    mock_create_cpp_structure, tmp_path
):
    generator = ServiceGenerator("test-service", "cpp", False, {})
    mock_create_project.return_value = True
    generator.lang_template_dir = tmp_path / "cpp"
    generator.lang_template_dir.mkdir()

    generator.create()

    mock_create_cpp_structure.assert_called_once()
    mock_log_success.assert_called_once_with("Cpp service 'test-service' created successfully in 'test-service'!")


@patch.object(ServiceGenerator, '_create_go_structure')
@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'create_architecture_docs')
@patch.object(ServiceGenerator, 'write_template')
@patch.object(ServiceGenerator, 'init_basic_structure')
@patch.object(ServiceGenerator, 'create_project')
@patch.object(ServiceGenerator, 'log_success')
def test_create_go_language_selection(
    mock_log_success, mock_create_project, mock_init_basic_structure,
    mock_write_template, mock_create_architecture_docs, mock_write_content,
    mock_create_go_structure, tmp_path
):
    generator = ServiceGenerator("test-service", "go", False, {})
    mock_create_project.return_value = True
    generator.lang_template_dir = tmp_path / "go"
    generator.lang_template_dir.mkdir()

    generator.create()

    mock_create_go_structure.assert_called_once()
    mock_log_success.assert_called_once_with("Go service 'test-service' created successfully in 'test-service'!")


def test_unsupported_language_does_not_call_structure_method(tmp_path):
    """Test that unsupported languages don't call any language-specific structure method."""
    with patch.object(ServiceGenerator, 'create_project', return_value=True), \
         patch.object(ServiceGenerator, 'init_basic_structure'), \
         patch.object(ServiceGenerator, 'write_template'), \
         patch.object(ServiceGenerator, 'create_architecture_docs'), \
         patch.object(ServiceGenerator, 'write_content'), \
         patch.object(ServiceGenerator, 'log_success'), \
         patch.object(ServiceGenerator, '_create_python_structure') as mock_python, \
         patch.object(ServiceGenerator, '_create_rust_structure') as mock_rust, \
         patch.object(ServiceGenerator, '_create_cpp_structure') as mock_cpp, \
         patch.object(ServiceGenerator, '_create_go_structure') as mock_go:

        generator = ServiceGenerator("test-service", "unsupported", False, {})
        generator.lang_template_dir = tmp_path / "unsupported"
        generator.lang_template_dir.mkdir()

        with pytest.raises(LanguageNotSupportedError):
            generator.create()

        mock_python.assert_not_called()
        mock_rust.assert_not_called()
        mock_cpp.assert_not_called()
        mock_go.assert_not_called()


@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'write_template')
def test_create_typescript_structure(mock_write_template, mock_write_content, service_generator):
    generator = ServiceGenerator("test-service", "typescript", False, {})
    generator._create_typescript_structure()

    expected_calls = [
        call("src/main.ts", "typescript/src/main.ts.tpl"),
        call("src/config/env.ts", "typescript/src/config/env.ts.tpl"),
        call("src/routes/health.ts", "typescript/src/routes/health.ts.tpl"),
        call("tests/health.test.ts", "typescript/tests/health.test.ts.tpl"),
    ]

    mock_write_template.assert_has_calls(expected_calls, any_order=True)
    mock_write_content.assert_called_once_with(".env.example", "HOST=0.0.0.0\nPORT=8080\nLOG_LEVEL=info\n")


@patch.object(ServiceGenerator, 'create_directories')
@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'write_template')
def test_create_typescript_structure_with_postgres_database(
    mock_write_template,
    mock_write_content,
    mock_create_directories,
    service_generator,
):
    generator = ServiceGenerator("test-service", "typescript", False, {}, database="postgres")
    generator._create_typescript_structure()

    mock_write_template.assert_any_call("src/clients/database.ts", "typescript/src/clients/database.ts.tpl")
    assert "package.json" not in [c.args[0] for c in mock_write_template.call_args_list]
    assert generator._profile_extension_vars() == {"package.json": {"database": "postgres"}}
    mock_write_template.assert_any_call(
        "migrations/001_initial.sql",
        "typescript/extensions/database/migrations.sql.tpl",
    )
    mock_write_content.assert_called_once_with(
        ".env.example",
        "HOST=0.0.0.0\nPORT=8080\nLOG_LEVEL=info\n"
        "DATABASE_URL=postgres://postgres:postgres@127.0.0.1:5432/postgres\n",
    )
    mock_create_directories.assert_called_once_with(["migrations"])


@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'write_template')
def test_create_typescript_structure_with_sqlite_database(mock_write_template, mock_write_content):
    generator = ServiceGenerator("test-service", "typescript", False, {}, database="sqlite")
    generator._create_typescript_structure()

    mock_write_template.assert_has_calls(
        [
            call("src/config/env.ts", "typescript/src/config/env.ts.tpl", database="sqlite"),
            call("src/clients/database.ts", "typescript/extensions/sqlite/database.ts.tpl"),
            call("tests/database.test.ts", "typescript/extensions/sqlite/database.test.ts.tpl"),
            call("migrations/001_initial.sql", "typescript/extensions/sqlite/migration.sql.tpl"),
            call(".dockerignore", "typescript/extensions/sqlite/dockerignore.tpl"),
            call("docs/operations/sqlite.md", "typescript/extensions/sqlite/operations.md.tpl"),
        ],
        any_order=True,
    )
    written = [c.args[1] for c in mock_write_template.call_args_list]
    assert "typescript/src/clients/database.ts.tpl" not in written
    assert "typescript/extensions/database/migrations.sql.tpl" not in written
    assert generator._profile_extension_vars() == {
        "package.json": {},
        ".gitignore": {"database": "sqlite"},
        "Dockerfile": {"database": "sqlite"},
    }
    mock_write_content.assert_called_once_with(
        ".env.example",
        "HOST=0.0.0.0\nPORT=8080\nLOG_LEVEL=info\nSQLITE_PATH=data/app.sqlite3\n",
    )


@patch.object(ServiceGenerator, 'write_content')
@patch.object(ServiceGenerator, 'write_template')
def test_create_typescript_structure_with_mysql_database(mock_write_template, mock_write_content):
    generator = ServiceGenerator("test-service", "typescript", False, {}, database="mysql", auth="jwt")
    generator._create_typescript_structure()

    mock_write_template.assert_has_calls(
        [
            call("src/config/env.ts", "typescript/src/config/env.ts.tpl", database="mysql", auth="jwt"),
            call("src/clients/database.ts", "typescript/extensions/mysql/database.ts.tpl"),
            call("tests/database.test.ts", "typescript/extensions/mysql/database.test.ts.tpl"),
            call("migrations/001_initial.sql", "typescript/extensions/mysql/migration.sql.tpl"),
            call(".dockerignore", "typescript/extensions/mysql/dockerignore.tpl"),
            call("docs/operations/mysql.md", "typescript/extensions/mysql/operations.md.tpl"),
        ],
        any_order=True,
    )
    written = [c.args[1] for c in mock_write_template.call_args_list]
    assert "typescript/src/clients/database.ts.tpl" not in written
    assert "typescript/extensions/database/migrations.sql.tpl" not in written
    assert generator._profile_extension_vars()["package.json"] == {"auth": "jwt", "database": "mysql"}
    assert ".gitignore" not in generator._profile_extension_vars()
    mock_write_content.assert_called_once_with(
        ".env.example",
        "HOST=0.0.0.0\nPORT=8080\nLOG_LEVEL=info\nDATABASE_URL=mysql://app:app@127.0.0.1:3306/app\n"
        "JWT_SECRET=\nJWT_ALGORITHM=HS256\nJWT_ISSUER=test-service\nJWT_ACCESS_TOKEN_SECONDS=1800\n",
    )


def test_typescript_alias_normalizes_to_template_directory():
    generator = ServiceGenerator("test-service", "ts", False, {})

    assert generator.lang == "typescript"
    assert generator.lang_template_dir == generator.template_dir / "typescript"


def test_cloudflare_worker_runtime_alias_normalizes():
    generator = ServiceGenerator("test-service", "ts", False, {}, runtime="cf-worker")

    assert generator.lang == "typescript"
    assert generator.runtime == "cloudflare-workers"


def test_cloudflare_worker_template_plan_for_rust():
    generator = ServiceGenerator("edge-rust", "rust", False, {}, runtime="cloudflare-workers")

    templates = generator._cloudflare_worker_template_plan().templates

    assert TemplateConfig("wrangler.toml", "cloudflare-workers/rust/wrangler.toml.tpl") in templates
    assert TemplateConfig("Cargo.toml", "cloudflare-workers/rust/Cargo.toml.tpl") in templates
    assert TemplateConfig("src/lib.rs", "cloudflare-workers/rust/src/lib.rs.tpl") in templates


@patch.object(ServiceGenerator, 'execute_create_flow')
def test_create_cloudflare_worker_uses_worker_flow(mock_execute_create_flow, tmp_path):
    generator = ServiceGenerator("edge-api", "typescript", False, {}, runtime="cloudflare-workers")
    generator.template_dir = tmp_path
    worker_templates = tmp_path / "cloudflare-workers" / "typescript"
    worker_templates.mkdir(parents=True)
    mock_execute_create_flow.return_value = True

    generator.create()

    mock_execute_create_flow.assert_called_once()
    kwargs = mock_execute_create_flow.call_args.kwargs
    assert kwargs["directories"] == [
        "src",
        "tests",
        ".kickstart",
        ".agents/skills",
        "docs/architecture",
        "docs/contracts",
        "docs/operations",
        "docs/decisions",
        "docs/ideas",
        "docs/plans",
    ]
    assert "architecture_title" not in kwargs
    assert architecture_title(kwargs["scaffold_contract"], "edge-api") == "edge-api Cloudflare Worker Architecture Notes"
    assert kwargs["scaffold_contract"].project_kind == "service"
    assert kwargs["scaffold_contract"].execution_models == ("cloudflare-worker",)
    assert kwargs["scaffold_contract"].runtime_platforms == ("cloudflare-workers",)
    assert kwargs["scaffold_contract"].artifacts == ScaffoldArtifacts(worker="wrangler")
    assert kwargs["scaffold_contract"].provider_targets == ("cloudflare",)
    assert kwargs["success_message"].startswith(
        "Typescript Cloudflare Worker 'edge-api' created successfully in 'edge-api'!"
    )
    assert "make check" in kwargs["success_message"]
    assert "docs/contracts/README.md" in kwargs["success_message"]
    assert "docs/operations/README.md" in kwargs["success_message"]
    assert ".kickstart/scaffold.json" in kwargs["success_message"]


def test_cloudflare_worker_rejects_helm():
    generator = ServiceGenerator("edge-api", "typescript", False, {}, helm=True, runtime="cloudflare-workers")

    with pytest.raises(ValueError, match="does not support Helm"):
        generator.create()


def test_cloudflare_worker_rejects_unsupported_language():
    generator = ServiceGenerator("edge-api", "cpp", False, {}, runtime="cloudflare-workers")

    with pytest.raises(LanguageNotSupportedError):
        generator.create()


def test_service_rejects_unknown_runtime():
    generator = ServiceGenerator("edge-api", "typescript", False, {}, runtime="lambda")

    with pytest.raises(ValueError, match="Unsupported service runtime"):
        generator.create()
