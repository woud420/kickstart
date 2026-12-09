"""Executed inside a generated project by test_python_mysql.py.

Argument: `example` when the project was generated with --example sample code,
or `plain` when it was not. KICKSTART_TEST_MYSQL_DSN must name a user that can
create databases and users.
"""

import asyncio
import os
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import quote

import asyncmy
from fastapi.testclient import TestClient
import pytest

from src.clients.database import close_pool, connection_options, create_pool, health_check, transaction
from src.config.settings import Settings
from src.main import create_app

EXAMPLE = sys.argv[1] == "example"
SEED = Path("migrations/001_initial.sql")
ADMIN_URL = os.environ["KICKSTART_TEST_MYSQL_DSN"]
KEY_FILE = os.environ.get("KICKSTART_TEST_MYSQL_PUBLIC_KEY_FILE")
SERVER_PUBLIC_KEY = Path(KEY_FILE).read_bytes() if KEY_FILE else None


async def query(url: str, statement: str, *args: str | int) -> tuple[tuple[str | int, ...], ...]:
    """Run one statement in a fresh session, which sees only committed work."""
    options = connection_options(url)
    async with (
        asyncmy.connect(
            host=options.host,
            port=options.port,
            user=options.user,
            password=options.password,
            database=options.database,
            autocommit=True,
            server_public_key=SERVER_PUBLIC_KEY,
        ) as connection,
        connection.cursor() as cursor,
    ):
        await cursor.execute(statement, args or None)
        return tuple(await cursor.fetchall())


async def names(url: str) -> list[str]:
    return [str(row[0]) for row in await query(url, "SELECT name FROM example_items ORDER BY id")]


async def insert(connection: asyncmy.Connection, name: str | None) -> None:
    async with connection.cursor() as cursor:
        await cursor.execute("INSERT INTO example_items (name) VALUES (%s)", (name,))


def check_http() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/healthz").status_code == 200
        paths = client.get("/openapi.json").json()["paths"]
        if not EXAMPLE:
            assert list(paths) == ["/healthz"]
            return
        response = client.post("/users", json={"email": "http@example.com"})
        assert response.status_code == 201
        assert client.get(f"/users/{response.json()['id']}").json() == response.json()


async def check_seed(url: str, pool: asyncmy.Pool) -> None:
    for _ in range(2):
        async with pool.acquire() as connection, connection.cursor() as cursor:
            await cursor.execute(SEED.read_text())
    table = await query(
        url,
        "SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'example_items'",
    )
    assert len(table) == 1 and table[0][0] == "InnoDB", table
    assert str(table[0][1]).startswith("utf8mb4"), table


async def check_transactions(url: str, pool: asyncmy.Pool) -> None:
    async with pool.acquire() as connection:
        await insert(connection, "autocommitted")
    async with transaction(pool) as connection:
        await insert(connection, "committed naïve ✓ 🐬")
    with pytest.raises(LookupError):
        async with transaction(pool) as connection:
            await insert(connection, "rolled back")
            raise LookupError("abort")
    async with pool.acquire() as connection:
        await connection.begin()
        await insert(connection, "abandoned")
    assert await names(url) == ["autocommitted", "committed naïve ✓ 🐬"]


async def check_constraints(pool: asyncmy.Pool) -> None:
    with pytest.raises(asyncmy.IntegrityError):
        async with pool.acquire() as connection:
            await insert(connection, None)
    async with pool.acquire() as connection, connection.cursor() as cursor:
        await cursor.execute(
            "CREATE TABLE probe_children (item_id BIGINT UNSIGNED NOT NULL, "
            "FOREIGN KEY (item_id) REFERENCES example_items (id)) ENGINE=InnoDB"
        )
        with pytest.raises(asyncmy.IntegrityError):
            await cursor.execute("INSERT INTO probe_children (item_id) VALUES (%s)", (999999,))


async def check_database(url: str, user: str) -> None:
    os.environ["DATABASE_URL"] = url
    pool = await create_pool(Settings().database_url, server_public_key=SERVER_PUBLIC_KEY)
    try:
        health = await health_check(pool)
        assert health["status"] == "ok" and health["database"] == "mysql", health
        assert health["version"][:1].isdigit(), health
        await check_seed(url, pool)
        await check_transactions(url, pool)
        await check_constraints(pool)
        check_http()
        tables = await query(url, "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")
        assert sorted(str(row[0]) for row in tables) == ["example_items", "probe_children"]
        assert len(await names(url)) == 2
    finally:
        await close_pool(pool)
    deadline = time.monotonic() + 10
    count = "SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE USER = %s"
    while (await query(ADMIN_URL, count, user))[0][0]:
        assert time.monotonic() < deadline, "close_pool left server connections open"
        await asyncio.sleep(0.2)


async def main() -> None:
    admin = connection_options(ADMIN_URL)
    name = "probe_" + secrets.token_hex(6)
    password = "p@ss:/?#%" + secrets.token_hex(8)
    url = f"mysql://{quote(name, safe='')}:{quote(password, safe='')}@{admin.host}:{admin.port}/{name}"
    await query(ADMIN_URL, f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
    await query(ADMIN_URL, f"CREATE USER '{name}'@'%%' IDENTIFIED BY %s", password)
    try:
        await query(ADMIN_URL, f"GRANT ALL PRIVILEGES ON `{name}`.* TO '{name}'@'%'")
        version = await query(ADMIN_URL, "SELECT VERSION()")
        # The fresh MySQL account exercises RSA before the server caches its credentials.
        if "MariaDB" not in str(version[0][0]):
            plugin = await query(ADMIN_URL, "SELECT plugin FROM mysql.user WHERE user = %s", name)
            assert plugin == (("caching_sha2_password",),), plugin
        await check_database(url, name)
    finally:
        await query(ADMIN_URL, f"DROP USER IF EXISTS '{name}'@'%'")
        await query(ADMIN_URL, f"DROP DATABASE IF EXISTS `{name}`")


if __name__ == "__main__":
    asyncio.run(main())
