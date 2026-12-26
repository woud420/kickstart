"""Closed evidence rules for recorded scaffold facts.

Each rule names the existence-only evidence that supports one recorded value.
A value is supported when any one item exists; a value without a rule is not
checked. Rules never inspect behavior or compare file contents. Paths ending in
`/` are directories, other paths are files, and dependency names are matched
against the names declared in the repository's dependency manifests.
See docs/decisions/recorded-fact-evidence.md.
"""

from dataclasses import dataclass
from typing import Literal

EvidenceKind = Literal["path", "dependency"]


@dataclass(frozen=True)
class Evidence:
    """One existence check: a repository path or a declared dependency name."""

    kind: EvidenceKind
    target: str

    def describe(self) -> str:
        return f"{self.kind} {self.target}"


@dataclass(frozen=True)
class FactRule:
    """Evidence accepted for one recorded value of one manifest fact."""

    fact: str
    value: str
    evidence: tuple[Evidence, ...]


def _paths(*targets: str) -> tuple[Evidence, ...]:
    return tuple(Evidence("path", target) for target in targets)


def _dependencies(*names: str) -> tuple[Evidence, ...]:
    return tuple(Evidence("dependency", name) for name in names)


_COMPOSE_FILES = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
_DATABASE_CLIENT = _paths("src/clients/database.py", "src/clients/database.rs", "src/clients/database.ts")
_HELM = _paths("helm/", "infra/helm/", "charts/")
_KUSTOMIZE = _paths("infra/k8s/", "k8s/")
_WRANGLER = (
    *_paths("wrangler.toml", "wrangler.json", "wrangler.jsonc", "infra/cloudflare/workers/"),
    *_dependencies("wrangler"),
)

# Dependency names are normalized: lowercase, Python and Rust separators as `-`,
# Go module paths without a trailing major-version segment.
FACT_RULES: tuple[FactRule, ...] = (
    FactRule(
        "extensions.database",
        "postgres",
        (
            *_dependencies(
                "asyncpg",
                "psycopg",
                "psycopg2",
                "psycopg2-binary",
                "pg",
                "postgres",
                "tokio-postgres",
                "sqlx",
                "github.com/jackc/pgx",
                "github.com/lib/pq",
            ),
            *_DATABASE_CLIENT,
        ),
    ),
    FactRule(
        "extensions.database",
        "sqlite",
        (
            *_dependencies("aiosqlite", "better-sqlite3", "rusqlite", "sqlx", "github.com/mattn/go-sqlite3"),
            *_DATABASE_CLIENT,
        ),
    ),
    FactRule(
        "extensions.database",
        "mysql",
        (
            *_dependencies(
                "asyncmy",
                "aiomysql",
                "pymysql",
                "mysqlclient",
                "mysql-connector-python",
                "mysql2",
                "mysql-async",
                "sqlx",
                "github.com/go-sql-driver/mysql",
            ),
            *_DATABASE_CLIENT,
        ),
    ),
    FactRule(
        "extensions.cache",
        "redis",
        (
            *_dependencies("redis", "ioredis", "github.com/redis/go-redis"),
            *_paths("src/clients/cache.py", "src/clients/cache.rs", "src/clients/cache.ts"),
        ),
    ),
    FactRule(
        "extensions.auth",
        "jwt",
        (
            *_dependencies(
                "python-jose", "pyjwt", "joserfc", "authlib", "jsonwebtoken", "jose", "github.com/golang-jwt/jwt"
            ),
            *_paths("src/handler/auth.py", "src/handler/auth.rs", "src/handler/auth.ts"),
        ),
    ),
    FactRule("artifacts.image", "dockerfile", _paths("Dockerfile", "Containerfile")),
    FactRule("artifacts.kubernetes", "helm", _HELM),
    FactRule("artifacts.kubernetes", "kustomize", _KUSTOMIZE),
    FactRule(
        "artifacts.local",
        "compose",
        _paths(*(f"{directory}{name}" for directory in ("", "infra/docker/") for name in _COMPOSE_FILES)),
    ),
    FactRule("artifacts.package", "python", _paths("pyproject.toml", "setup.py", "setup.cfg")),
    FactRule("artifacts.package", "rust", _paths("Cargo.toml")),
    FactRule("artifacts.package", "typescript", _paths("package.json")),
    FactRule(
        "artifacts.static_site",
        "vite",
        (*_paths("vite.config.ts", "vite.config.js", "vite.config.mjs", "vite.config.mts"), *_dependencies("vite")),
    ),
    FactRule("artifacts.worker", "wrangler", _WRANGLER),
    FactRule("artifacts.iac", "terraform", _paths("infra/terraform/", "terraform/")),
    FactRule("artifacts.ci", "github-actions", _paths(".github/workflows/")),
    FactRule("execution.platforms", "kubernetes", (*_HELM, *_KUSTOMIZE)),
    FactRule("execution.platforms", "cloudflare-workers", _WRANGLER),
)

UNCHECKED_FIELDS: tuple[str, ...] = (
    "project.*",
    "execution.models",
    "provider.targets",
    "lifecycle",
    "knowledge_adapter",
    "composition",
)
