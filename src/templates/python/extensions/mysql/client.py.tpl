"""Asynchronous MySQL connection helpers for {{ service_name }}."""

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from ssl import SSLContext
from urllib.parse import unquote, urlsplit

import asyncmy

DEFAULT_PORT = 3306


@dataclass(frozen=True)
class ConnectionOptions:
    """Driver arguments decoded from a mysql:// URL."""

    host: str
    port: int
    user: str
    password: str = field(repr=False)
    database: str


def connection_options(database_url: str) -> ConnectionOptions:
    """Decode mysql://user:password@host:port/database into driver arguments."""
    parts = urlsplit(database_url)
    database = unquote(parts.path.removeprefix("/"))
    if parts.scheme != "mysql" or not parts.hostname or not database:
        raise ValueError("expected a URL like mysql://user:password@host:3306/database")
    return ConnectionOptions(
        host=parts.hostname,
        port=parts.port or DEFAULT_PORT,
        user=unquote(parts.username or ""),
        password=unquote(parts.password or ""),
        database=database,
    )


async def create_pool(
    database_url: str, *, ssl: SSLContext | None = None, server_public_key: bytes | None = None
) -> asyncmy.Pool:
    """Create a pool whose single statements commit; group writes with transaction()."""
    options = connection_options(database_url)
    return await asyncmy.create_pool(
        host=options.host,
        port=options.port,
        user=options.user,
        password=options.password,
        database=options.database,
        charset="utf8mb4",
        autocommit=True,
        ssl=ssl,
        server_public_key=server_public_key,
    )


async def close_pool(pool: asyncmy.Pool) -> None:
    """Close the pool and wait for its connections to close."""
    pool.close()
    await pool.wait_closed()


@asynccontextmanager
async def transaction(pool: asyncmy.Pool) -> AsyncIterator[asyncmy.Connection]:
    """Commit when the block finishes; roll back and re-raise when it raises."""
    async with pool.acquire() as connection:
        await connection.begin()
        try:
            yield connection
        except BaseException:
            await connection.rollback()
            raise
        await connection.commit()


async def health_check(pool: asyncmy.Pool) -> Mapping[str, str]:
    """Return a small database health payload without applying migrations."""
    async with pool.acquire() as connection, connection.cursor() as cursor:
        await cursor.execute("SELECT VERSION()")
        row = await cursor.fetchone()
    return {"status": "ok", "database": "mysql", "version": str(row[0])}
