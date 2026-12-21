# MySQL service extension

Python/FastAPI and TypeScript container services support MySQL:

```bash
kickstart create service orders-api --lang python --database mysql
kickstart create service orders-api --lang typescript --database mysql
```

Rust services are a later, separate slice; until it lands, `--database mysql`
fails for them like it does for Go, C++, Python minimal services and Cloudflare
Workers, before anything is written. The manifest records
`extensions.database: mysql`; the generated client, settings, seed, tests and
guide are user-owned seeds after creation. The sections below state the
contract through the Python implementation; [TypeScript](#typescript) records
how it applies there.

## Dependency

The client uses [asyncmy](https://github.com/long2ice/asyncmy)
`>=0.3.0,<0.4` and `cryptography>=46,<52`. No ORM, query builder or migration
tool is generated.

- asyncmy is an asyncio driver with a connection pool and explicit
  `begin`/`commit`/`rollback`. It ships type information, so the generated
  strict `mypy` gate checks the client without a missing-imports override or a
  `type: ignore`. It publishes wheels for every Python minor the generated CI
  matrix runs, on Linux (glibc and musl), macOS and Windows. aiomysql, the
  pure-Python alternative, ships no type information.
- `cryptography` is declared because asyncmy uses it without depending on it:
  MySQL 8's default `caching_sha2_password` login encrypts the password with
  the server's RSA key on the first, uncached login over an unencrypted
  connection, and the driver fails that login without `cryptography`.

## Configuration

`Settings.database_url` is loaded from `DATABASE_URL`, including the normal
`.env` settings file. The extension's `.env.example` is the core one
(`SERVICE_NAME`, `ENVIRONMENT`, `HOST`, `PORT`) plus
`DATABASE_URL=mysql://app:app@127.0.0.1:3306/app`, which is also the setting's
default and matches the local server below.

- The name is `DATABASE_URL` because the Postgres contract and the TypeScript
  Postgres service already call the connection URL that; changing engines
  changes the URL scheme, not the variable.
- It is one URL, `mysql://user:password@host:port/database`, so the password
  lives in one secret value. Reserved characters in the user or password are
  percent-encoded; the port defaults to 3306. Other schemes, or a URL without a
  host or database, raise `ValueError` without echoing the URL.
- Unlike Python Postgres, whose helper only takes a caller-supplied URL, the
  URL is a loaded setting, as `SQLITE_PATH` is for SQLite: a server database is
  not usable without a configured target, and the generated tests read it.

Generating the project, importing the client or loading settings opens no
connection.

## Connection helper

`src/clients/database.py` provides:

- `connection_options(url)`: the decoded host, port, user, password and
  database. The password is left out of the options' `repr`.
- `create_pool(url, *, ssl=None, server_public_key=None)`: an asyncmy pool using
  `utf8mb4` and autocommit. Supply a verifying `ssl.SSLContext` for TLS or
  trusted server public key bytes for RSA password authentication. It opens its
  first connection immediately.
- `transaction(pool)`: an `async with` block on one pooled connection.
- `health_check(pool)`: runs `SELECT VERSION()` and returns
  `{"status": "ok", "database": "mysql", "version": ...}` without applying a
  schema.
- `close_pool(pool)`: closes the pool and waits for its connections.

The application does not create a pool on startup, and the health route does
not query the database; the generated guide shows how to create one pool in a
FastAPI lifespan. With `--example`, the sample users API stays in memory.

## Transactions

Single statements commit on their own, as they do with asyncpg's default for
Python Postgres. Statements that must succeed together go in
`async with transaction(pool) as connection`, which starts a transaction,
commits when the block finishes and rolls back when it raises, then re-raises.
A connection returned to the pool with a transaction still open is closed
instead of reused, so the server rolls that work back. MySQL commits schema
statements (`CREATE`, `ALTER`, `DROP`) immediately, inside or outside a
transaction.

## Migration

`migrations/001_initial.sql` is an ordinary, user-owned MySQL seed, written with
or without `--example`, as SQLite's is. It creates one `example_items` table on
the InnoDB engine, which provides transactions and foreign keys, with the
`utf8mb4` character set, which stores all of Unicode. The generated guide
applies it with the `mysql` client. There is no automatic startup migration,
version ledger, schema diff or rollback manager, and because schema statements
commit immediately, a failed run is not rolled back.

## Local development

No MySQL server, Compose file, volume or Kubernetes resource is generated. The
generated `docs/operations/mysql.md` starts a disposable MySQL 8.4 container
with `docker run`, bound to `127.0.0.1:3306` with the credentials in
`.env.example`, and applies the seed through `docker exec`. Python services do
not generate Compose files for any extension, and Postgres also leaves the
server to the owner; a documented command adds no new generated artifact to
record or keep in sync. Any reachable MySQL server works instead.

`.env` is excluded from Git and Docker build contexts because `DATABASE_URL`
carries the password. With asyncmy 0.3, the first `caching_sha2_password` login
requires TLS or a trusted server public key. The local example reads the key
directly from the disposable container. Use a verifying TLS context for deployed
services. Pinning a key protects the password exchange on an unencrypted
connection, while queries and results remain unencrypted.

## Tests

The generated `tests/unit/clients/test_database.py` runs in the project's own
`make check` without a server, as the Postgres helper tests do. It covers URL
decoding and rejection, the setting loaded from `DATABASE_URL`, the pool
options passed to the driver, commit and rollback through `transaction`, the
health payload and pool closure, using fakes for the driver.

The CI job **Python MySQL contract** runs the same helpers against MySQL 8.4.
It generates a MySQL service, installs its dependencies from its
`pyproject.toml` into that project's own virtualenv, and runs
`tests/fixtures/python_mysql_probe.py` with and without `--example`. The probe
creates a disposable database and a `caching_sha2_password` user whose password
needs percent-encoding, then connects through `Settings.database_url` and
`create_pool` with the server public key read directly from the test container.
This exercises the RSA path that needs `cryptography`. The probe applies the
generated seed twice and checks the InnoDB,
`utf8mb4` table, autocommit, commit and rollback through `transaction`, that an
abandoned open transaction is discarded, NOT NULL and foreign-key enforcement,
a four-byte `utf8mb4` round trip, the health payload, that the only route is
`/healthz` without `--example` and that example HTTP users are not stored in
MySQL with it, and that `close_pool` leaves no server connections open.

CI runs MySQL 8.4 only. Before the asyncmy 0.3 upgrade, the test also passed on
MySQL 8.0.46 and 9.7.4 and on MariaDB 12.3.4 and 13.1.2. On MariaDB the probe
skips its `caching_sha2_password` check: MariaDB assigns
`mysql_native_password` to the test user, so the first login does not take the
RSA path and `cryptography` is not exercised there.

To run it locally against a disposable server, generate a `--database mysql`
service, install its main and dev groups into its own in-project virtualenv
(the probe imports pytest), then point the test at that interpreter. The DSN's
user must be able to create databases and users. Set
`KICKSTART_TEST_MYSQL_PUBLIC_KEY_FILE` to the trusted public key for MySQL's
`caching_sha2_password` login:

```bash
POETRY_VIRTUALENVS_IN_PROJECT=true poetry -C /absolute/path/to/generated-project install --no-root
KICKSTART_TEST_MYSQL_DSN=mysql://root:root@127.0.0.1:3306/kickstart_test \
KICKSTART_TEST_MYSQL_PUBLIC_KEY_FILE=/absolute/path/to/mysql-public-key.pem \
KICKSTART_GENERATED_PYTHON=/absolute/path/to/generated-project/.venv/bin/python \
poetry run pytest tests/integration/services/test_python_mysql.py -v
```

Without the DSN the server tests skip. With a DSN, missing dependencies,
connection failures or behavioural failures fail the test.

## TypeScript

TypeScript container services follow the same contract with these
language-specific choices.

### Dependency

The client uses [mysql2](https://github.com/sidorares/node-mysql2) `^3.26.0`.
No ORM, query builder or migration tool is generated.

- The service runs on Bun (`make dev`, `make run` and the Docker image), and
  its Vitest suite runs on Node.js, so the driver must load in both. mysql2 is
  plain JavaScript on `node:net` and `node:crypto`, ships its own type
  declarations and needs no native build. Bun's built-in `Bun.SQL` also speaks
  MySQL, but exists only in Bun and would move the client's tests off Node.js.
- 3.26.0 is the first release that refuses to fetch the server's RSA public key
  over an unencrypted connection unless `allowPublicKeyRetrieval` is set, which
  gives the same login posture as asyncmy 0.3 below.

### Configuration

`env.DATABASE_URL` in `src/config/env.ts` is loaded from `DATABASE_URL`, default
`mysql://app:app@127.0.0.1:3306/app`; Bun loads `.env` when it runs the service.
`.env.example` is the core one (`HOST`, `PORT`, `LOG_LEVEL`) plus
`DATABASE_URL`, and the JWT settings when `--auth jwt` is selected. The URL
rules are the Python ones: one URL, percent-encoded reserved characters, port
3306 by default, and other schemes or a URL without a host or database rejected
without echoing it.

### Connection helper

`src/clients/database.ts` exports:

- `connectionOptions(url)`: the decoded host, port, user, password and
  database. The password is a private field behind a getter, so logging or
  serializing the options leaves it out.
- `createDatabasePool(url, { ssl, serverPublicKey })`: a mysql2 pool using
  `utf8mb4` with `resetOnRelease`. Supply TLS options or the trusted server
  public key, as with Python. Unlike Python's `create_pool`, it opens no
  connection until the first query, like the TypeScript Postgres client; the
  generated guide calls `healthCheck` at startup to fail fast.
- `transaction(pool, work)`: runs `work` on one pooled connection between
  `BEGIN` and `COMMIT`.
- `healthCheck(pool)`: runs `SELECT VERSION()` and returns
  `{ status: "ok", database: "mysql", version }`, parsing the row with zod.
- `closeDatabasePool(pool)`: ends the pool and its connections.

The helpers accept the parts of a pool they use, which a mysql2 pool satisfies,
so the generated tests need no type assertions; inside `transaction`, `work`
receives the full mysql2 pool connection.

### Transactions

Single statements commit on their own, as in Python. `transaction` commits when
`work` resolves, and rolls back and rethrows when `work` or the commit throws.
A connection whose transaction cannot start or roll back is destroyed instead
of returned to the pool.

mysql2 returns a released connection to the pool as it is, so a transaction
left open on it would continue for the next caller, and that caller's next
`BEGIN` would commit it. The pool sets `resetOnRelease`, which sends
`COM_RESET_CONNECTION` on every release: the server rolls the unfinished work
back, and mysql2 clears its prepared-statement cache and character set for the
connection. This gives Python's guarantee that abandoned transactions are
discarded.

### Files and tests

`migrations/001_initial.sql` is the same seed, `docs/operations/mysql.md`
covers the same local server, key and seed commands with TypeScript usage, and a
`.dockerignore` excludes `.env`; the core `.gitignore` already does. The
Dockerfile is unchanged.

`tests/database.test.ts` runs in the project's own `make check` without a
server. It covers URL decoding and rejection without echoing the URL, the
password left out of logs and JSON, the setting loaded from `DATABASE_URL`
without creating a pool, the options passed to the driver (including
`resetOnRelease` and no key retrieval), commit, rollback, a failed commit, the
connection destroyed when it cannot roll back or begin, the health payload and
pool closure, using Vitest fakes for the driver.

The CI job **TypeScript MySQL contract** runs `tests/fixtures/typescript_mysql_probe.ts`
with Bun inside a generated project against MySQL 8.4. Like the Python probe, it
creates a database and a `caching_sha2_password` user whose password needs
percent-encoding. Before that user's first successful login, it checks that the
pool without a key fails with `PUBLIC_KEY_RETRIEVAL_NOT_ALLOWED` instead of
fetching the key. It then connects through `env.DATABASE_URL` and
`createDatabasePool` with the key read from the container, and checks the seed
applied twice, the InnoDB `utf8mb4` table, autocommit, that a transaction left
open on a released connection is rolled back, a four-byte `utf8mb4` write and a
prepared statement on that reset connection, commit and rollback through
`transaction`, NOT NULL and foreign-key enforcement, the `/healthz` route, and
that `closeDatabasePool` leaves no server connections open. To run it locally,
set the same `KICKSTART_TEST_MYSQL_DSN` and `KICKSTART_TEST_MYSQL_PUBLIC_KEY_FILE`
and run `poetry run pytest tests/integration/services/test_typescript_mysql.py -v`
with Bun on `PATH`; the test generates the project and installs its
dependencies.

CI runs MySQL 8.4 with Bun 1.4.4 only. On 2026-12-21 the probe also passed by
hand with Bun 1.4.5 on MySQL 8.4.13, 8.0.46 and 9.7.4 and on MariaDB 12.3.4 and
13.1.2, where it skips the `caching_sha2_password` and key-retrieval checks for
the reason given above. Against MySQL 8.4.13 started with
`--require-secure-transport=ON`, `createDatabasePool(url, { ssl: { ca,
rejectUnauthorized: true } })` with the container's CA connected over TLSv1.3.

## Not supported

- Rust, Go and C++ services, Python minimal services, and Cloudflare Workers.
- CI coverage for MariaDB and for MySQL versions other than 8.4. The contract
  tests run against them by hand, as described under Tests.
- Environment-based TLS settings, pool sizing options, an ORM, a migration runner, and
  provisioning a server, volume, backups or replication.
