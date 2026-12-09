"""Unit tests for the generated MySQL helpers (no server required)."""

from ssl import SSLContext, create_default_context
from types import TracebackType
from typing import cast

import asyncmy
import pytest

from src.clients import database
from src.config.settings import Settings


class FakeCursor:
    def __init__(self, log: list[str]) -> None:
        self.log = log

    async def __aenter__(self) -> "FakeCursor":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def execute(self, query: str) -> int:
        self.log.append(query)
        return 1

    async def fetchone(self) -> tuple[str]:
        return ("8.4.0",)


class FakeConnection:
    """Records the statements the helpers send."""

    def __init__(self) -> None:
        self.log: list[str] = []

    async def begin(self) -> None:
        self.log.append("BEGIN")

    async def commit(self) -> None:
        self.log.append("COMMIT")

    async def rollback(self) -> None:
        self.log.append("ROLLBACK")

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.log)


class FakeAcquire:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> FakeConnection:
        return self.connection

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None


class FakePool:
    """Stand-in for the asyncmy pool surface the helpers use."""

    def __init__(self) -> None:
        self.connection = FakeConnection()
        self.closed = False
        self.waited = False

    def acquire(self) -> FakeAcquire:
        return FakeAcquire(self.connection)

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        self.waited = self.closed


def test_connection_options_decode_credentials_and_default_port() -> None:
    options = database.connection_options("mysql://app%40ops:p%40ss%3A%2Fword@db.internal/orders")

    assert options == database.ConnectionOptions(
        "db.internal", 3306, "app@ops", "p@ss:/word", "orders"
    )
    assert database.connection_options("mysql://app:app@127.0.0.1:3307/app").port == 3307
    assert "p@ss" not in repr(options)


@pytest.mark.parametrize(
    "url",
    [
        "postgres://app:secret@127.0.0.1:5432/app",
        "mysql://app:secret@127.0.0.1:3306/",
        "mysql:///app",
    ],
)
def test_connection_options_reject_other_urls_without_echoing_them(url: str) -> None:
    with pytest.raises(ValueError, match="mysql://user:password@host") as error:
        database.connection_options(url)

    assert "secret" not in str(error.value)


def test_database_url_is_configured_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://svc:pw@db:3306/orders")

    assert Settings().database_url == "mysql://svc:pw@db:3306/orders"


async def test_create_pool_uses_utf8mb4_and_autocommit(monkeypatch: pytest.MonkeyPatch) -> None:
    pool = FakePool()
    received: dict[str, str | int | bool | SSLContext | bytes | None] = {}

    async def fake_create_pool(**options: str | int | bool | SSLContext | bytes | None) -> FakePool:
        received.update(options)
        return pool

    monkeypatch.setattr(asyncmy, "create_pool", fake_create_pool)

    tls = create_default_context()
    public_key = b"trusted test key"
    assert await database.create_pool(
        "mysql://app:app@127.0.0.1:3306/app", ssl=tls, server_public_key=public_key
    ) is pool
    assert received == {
        "host": "127.0.0.1",
        "port": 3306,
        "user": "app",
        "password": "app",
        "database": "app",
        "charset": "utf8mb4",
        "autocommit": True,
        "ssl": tls,
        "server_public_key": public_key,
    }


async def test_transaction_commits_when_the_block_finishes() -> None:
    pool = FakePool()

    async with database.transaction(cast(asyncmy.Pool, pool)) as connection:
        assert connection is pool.connection

    assert pool.connection.log == ["BEGIN", "COMMIT"]


async def test_transaction_rolls_back_and_reraises_when_the_block_raises() -> None:
    pool = FakePool()

    with pytest.raises(LookupError, match="missing row"):
        async with database.transaction(cast(asyncmy.Pool, pool)):
            raise LookupError("missing row")

    assert pool.connection.log == ["BEGIN", "ROLLBACK"]


async def test_health_check_reports_server_version() -> None:
    pool = FakePool()

    payload = await database.health_check(cast(asyncmy.Pool, pool))

    assert payload == {"status": "ok", "database": "mysql", "version": "8.4.0"}
    assert pool.connection.log == ["SELECT VERSION()"]


async def test_close_pool_waits_for_connections_to_close() -> None:
    pool = FakePool()

    await database.close_pool(cast(asyncmy.Pool, pool))

    assert pool.closed and pool.waited
