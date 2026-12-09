# MySQL operations

This service includes an asynchronous MySQL client and an initial SQL seed.
Application code chooses when to use them; the health route does not query the
database.

## Local server and configuration

Start a disposable MySQL 8.4 server whose credentials match `.env.example`:

```bash
docker run --rm --detach --name {{ service_name }}-mysql \
  --env MYSQL_RANDOM_ROOT_PASSWORD=yes \
  --env MYSQL_DATABASE=app --env MYSQL_USER=app --env MYSQL_PASSWORD=app \
  --publish 127.0.0.1:3306:3306 mysql:8.4
```

`docker stop {{ service_name }}-mysql` removes it and its data. Another
reachable MySQL server works too.

Run `make install`, copy `.env.example` to `.env` and set `DATABASE_URL` if
needed: `mysql://user:password@host:port/database`, with reserved characters in
the user or password percent-encoded. `Settings.database_url` reads it from the
environment or `.env`. Generation, imports and settings open no connection.

For this disposable container, read its authentication public key directly:

```bash
docker exec {{ service_name }}-mysql cat /var/lib/mysql/public_key.pem > mysql-public-key.pem
```

Read the key again if you recreate the container.

Apply the user-owned starter migration explicitly once the server accepts
connections:

```bash
docker exec -i {{ service_name }}-mysql mysql --user=app --password=app app < migrations/001_initial.sql
```

The seed creates `example_items`. It is not an automatic migration runner or
version ledger, and MySQL commits schema statements immediately, so a failed
run is not rolled back. Review and evolve it for the application before
production.

## Using the client

Create one pool when the application starts and close it when it stops, for
example with a FastAPI lifespan passed to `FastAPI(lifespan=lifespan)`:

```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from src.clients.database import close_pool, create_pool
from src.config.settings import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.database = await create_pool(
        get_settings().database_url,
        server_public_key=Path("mysql-public-key.pem").read_bytes(),
    )
    yield
    await close_pool(app.state.database)
```

Single statements commit on their own. Group statements that must succeed
together in `transaction(pool)`, which commits when the block finishes and
rolls back when it raises:

```python
async with transaction(pool) as connection, connection.cursor() as cursor:
    await cursor.execute("INSERT INTO example_items (name) VALUES (%s)", ("local example",))
```

Pass values as parameters (`%s`); never format them into SQL.
`health_check(pool)` runs `SELECT VERSION()` without applying the schema.
`make check` tests these helpers with fakes and needs no server.

## Storage and deployment

`.env` is excluded from Git and Docker build contexts because `DATABASE_URL`
holds the database password; supply it to deployed containers from a secret
store. This scaffold does not provision a MySQL server, volume, backups or TLS
settings. For deployed services, pass a verifying TLS context with
`create_pool(url, ssl=context)` to protect the connection. A pinned public key
protects the login password on an unencrypted connection, while queries and
results remain unencrypted. Obtain the key through a trusted channel.
