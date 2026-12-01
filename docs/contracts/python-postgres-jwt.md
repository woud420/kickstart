# Python Postgres and JWT

Python/FastAPI container services support Postgres alone or together with JWT
and/or Redis. Python's minimal framework does not support these extensions.
The capability registry is `src/generator/service_capabilities.py`.

## Generated behavior

| Component | Option | Contract |
| --- | --- | --- |
| `src/clients/database.py` | `--database postgres` | Explicit asyncpg pool creation, health check, and pool closure. The caller supplies the connection URL. |
| `tests/unit/clients/test_database.py` | `--database postgres` | Health-check test against a fake pool; no database required. |
| `src/handler/auth.py` (JWT) | `--auth jwt` | Token creation/verification and bcrypt hashing/verification; no database access or route registration. |
| `src/model/entities.py` | `--example` | Example `User` with `id` and `email`; not a database row model. |
| `src/model/repository.py` | `--example` | In-memory create/get operations. |
| `src/api/services.py`, `src/routes/users.py` | `--example` | Public example create/get routes using that in-memory repository, even with Postgres/JWT selected. |
| `migrations/001_initial.sql` | `--example` | Postgres example schema: users, profiles, UUID defaults, constraints, indexes, update triggers, and views. |

Without `--example` the service has only its health route, and no migration:
the users schema exists only to back the sample domain. Neither extension adds
a setting. `.env.example` lists exactly the fields of the generated `Settings`
(`SERVICE_NAME`, `ENVIRONMENT`, `HOST`, `PORT`), because nothing generated reads
a database URL or a token secret from configuration.

The app does not automatically connect a pool, apply migrations, read database
credentials into its settings, or persist example HTTP users. The Postgres
schema requires a username as well as an email; the HTTP example accepts only
an email because it uses independent in-memory storage. Its data is lost when
the process restarts.

Password storage, signup/login endpoints, account lookup, deactivation policy,
and route protection must be designed and wired by the application. Combining
`--database postgres --auth jwt` does not implement those features. Adding only
a `password_hash` column would not implement a login flow.

## Migration ownership

`migrations/001_initial.sql` is sample code, written only with `--example`. With
Postgres it is the Postgres users schema above, never the generic core example;
with no database extension it is the core example. SQLite owns its own separate
seed, with or without `--example`.

The Postgres schema does not contain the core example's `password_hash` or
`deactivated_at` columns. No currently emitted Python code queries them. Older
templates under `python/core/services/`, `python/core/model/entities/user/`,
`python/dao/`, and `python/repository/` are not part of the current core render
plan and do not establish a generated persistence contract.

Apply the example migration once to a new database, using a role that can install
`uuid-ossp` (or have an administrator install that extension first):

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 --single-transaction -f migrations/001_initial.sql
```

`DATABASE_URL` here is a caller-supplied connection string, not an automatically
loaded setting. The app owner must arrange pool lifecycle and pass that URL to
`create_pool`. The migration is not a migration runner or an upgrade path for
existing generated projects; its trigger creation is not rerunnable.

## Behavioral validation

The CI job **Python Postgres contract** installs a generated Postgres/JWT
project's dependencies from its `pyproject.toml` into that project's own
virtualenv and tests both configurations against Postgres 16. It applies
each generated migration in a transaction that is rolled back, exercises the
generated pool helpers, and checks inserts, constraints, JSONB, update triggers,
views, profile foreign keys, and cascading deletion. It also exercises the
generated HTTP and JWT helpers and verifies that example HTTP users do not
silently become database rows.

It runs each configuration with and without `--example`. Without it, the probe
checks the pool helpers against the server, that the only route is `/healthz`,
and that no migration was generated.

To run locally against a disposable database, generate a
`--database postgres --auth jwt` service, install its main and dev groups into
its own in-project virtualenv (the probe imports pytest), then point the test at
that interpreter:

```bash
POETRY_VIRTUALENVS_IN_PROJECT=true poetry -C /absolute/path/to/generated-project install --no-root
KICKSTART_TEST_POSTGRES_DSN=postgresql://postgres:postgres@localhost:5432/kickstart_test \
KICKSTART_GENERATED_PYTHON=/absolute/path/to/generated-project/.venv/bin/python \
poetry run pytest tests/integration/test_python_postgres.py -v
```

Without the DSN these database tests skip. With a DSN, missing dependencies,
connection failures, or behavioral failures fail the test. SQL text checks alone
are not evidence of database or authentication integration.
