# SQLite service extension

Python/FastAPI and TypeScript container services support SQLite:

```bash
kickstart create service local-api --lang python --database sqlite
kickstart create service local-api --lang typescript --database sqlite
```

Rust, Python minimal services, Cloudflare Workers and other
unsupported combinations fail before creating a project. SQLite here is a local
file database, not Cloudflare D1.

## Dependency, configuration and files

The Python client uses `aiosqlite>=0.22.1,<1` over Python's SQLite library.
It follows the driver's [asynchronous connection and cursor context managers](https://aiosqlite.omnilib.dev/en/stable/).
No database server, ORM or connection pool is generated.

`Settings.sqlite_path` is a `Path` loaded from `SQLITE_PATH`, including the
normal `.env` settings file; the extension's `.env.example` is the core one
(`SERVICE_NAME`, `ENVIRONMENT`, `HOST`, `PORT`) plus `SQLITE_PATH`. The example is `data/app.sqlite3`, relative to the
process working directory. Application code passes that path to
`connect_database`; importing the client or generating the project opens no
database. Entering the connection context creates missing parent directories.

The SQLite extension owns its environment example and initial migration seed,
with or without `--example`. The base Python content plan must not replace them
with Postgres examples.
The manifest records `extensions.database: sqlite`; generated helpers, settings,
migration and usage notes remain user-owned seeds after creation.

## Connections and transactions

`async with connect_database(path) as connection` enables foreign-key enforcement
for each connection and closes it on success or failure. SQLite requires this
[per-connection foreign-key setting](https://www.sqlite.org/foreignkeys.html).
The health helper executes a small query without applying a schema or creating
application records. Application code owns explicit `commit()` and `rollback()`;
leaving the context does not commit unfinished work. See Python's
[transaction-control contract](https://docs.python.org/3.12/library/sqlite3.html#transaction-control).

`migrations/001_initial.sql` is an ordinary, user-owned SQLite SQL seed with an
example table. The generated operations guide shows an explicit application
step. There is no automatic startup migration, version ledger, schema diff or
rollback manager. Owners must review and evolve the seed for their application.

With `--example`, the sample API repository remains in memory until application
code integrates the client. Enabling the extension does not silently replace its
storage or make the ordinary health route depend on a database.

## Local development and storage

The generated guide covers installation, configuration, applying the seed,
parameterized queries and explicit commits. Tests use temporary file databases
to prove reopening preserves committed records, closing rolls back unfinished
work, foreign keys are enforced, and connection contexts release resources.

The default data directory, SQLite files and local environment files are
excluded from Git and Docker build contexts. Custom paths need equivalent
application-owned exclusions. Containers need an explicitly selected persistent
mount for durable state; no volume, replication or deployment is provisioned.

## TypeScript

The sections above describe the Python client. TypeScript services follow the
same contract with these language-specific choices.

The service runs on Bun (`make dev`, `make run` and the Docker image), and its
Vitest suite runs on Node.js. The client uses
[`node:sqlite`](https://nodejs.org/api/sqlite.html), the synchronous SQLite
module built into both; Bun lists it as
[fully implemented](https://bun.com/docs/runtime/nodejs-compat). No npm package
or native build is added. `better-sqlite3` is not used because Bun refuses to
load it ([oven-sh/bun#4290](https://github.com/oven-sh/bun/issues/4290)), so
tests on Node.js would pass while the service failed at runtime. `bun:sqlite`
exists only in Bun and would move the tests off Node.js. Tests need Node.js
22.13 or later, where `node:sqlite` needs no flag. With no dependency to
declare, the recorded-fact check finds `src/clients/database.ts`.

`env.SQLITE_PATH` in `src/config/env.ts` is a non-blank string loaded from
`SQLITE_PATH`, default `data/app.sqlite3`; Bun loads `.env` when it runs the
service. `.env.example` is the core one (`HOST`, `PORT`, `LOG_LEVEL`) plus
`SQLITE_PATH`, and the JWT settings when `--auth jwt` is selected.

`src/clients/database.ts` exports:

- `openDatabase(path)` creates missing parent directories and opens a
  connection with foreign keys enforced; the caller closes it.
- `withDatabase(path, use)` opens a connection, awaits `use` and closes the
  connection on success or failure.
- `transaction(database, work)` runs synchronous work between `BEGIN` and
  `COMMIT`, and rolls back and rethrows when the work throws.
- `healthCheck(database)` runs a small query without applying a schema.

Every statement blocks the event loop while it runs. Statements outside
`transaction` commit at once in SQLite's autocommit mode, so `transaction`
takes the place of Python's explicit `commit()` and `rollback()`. Closing a
connection does not commit an unfinished transaction.

`migrations/001_initial.sql` is the same user-owned seed, and
`docs/operations/sqlite.md` applies it with a `bun -e` command.
`.gitignore` and a `.dockerignore` exclude the data directory, SQLite files and
`.env`. The Dockerfile creates `/app/data` for the non-root `bun` user, so the
default path opens in the container and a persistent volume can be mounted
there. `tests/database.test.ts` uses temporary files to cover create, read,
update and delete across reopening, commit and rollback, rollback on close,
foreign keys on each connection, connection cleanup and path configuration.
