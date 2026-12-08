# SQLite operations

This service includes a synchronous SQLite client built on `rusqlite` and an
initial SQL seed. Application code chooses when to use them; the generated
routes do not query the database.

## Configuration and local development

Run `make install`. `sqlite_path()` in `src/clients/database.rs` reads
`SQLITE_PATH` from the process environment and falls back to
`data/app.sqlite3`, relative to the process working directory. The service does
not load `.env` files: `.env.example` documents the variable, so export it in
your shell or set it in the container environment. `connect_database` creates
missing parent directories when it opens a connection; generation and builds do
not create a database.

`rusqlite` is built with its `bundled` feature, so SQLite is compiled into the
binary with the system C compiler. Neither development machines nor the runtime
image need a separate SQLite library.

Apply the user-owned starter migration explicitly, from application code:

```rust
let connection = connect_database(&sqlite_path())?;
connection.execute_batch(&std::fs::read_to_string("migrations/001_initial.sql")?)?;
```

or with the `sqlite3` shell, when it is installed:

```bash
mkdir -p data && sqlite3 data/app.sqlite3 < migrations/001_initial.sql
```

The seed creates `example_items`. It is not an automatic migration runner or
version ledger. Review and evolve it for the application before production.

## Queries and transactions

A single statement outside a transaction commits immediately. Group related
writes in a transaction and commit it explicitly; a transaction dropped without
`commit()` rolls back, and dropping or closing a connection rolls back any
transaction it left open. Use parameterized queries:

```rust
let mut connection = connect_database(&sqlite_path())?;
let transaction = connection.transaction()?;
transaction.execute("INSERT INTO example_items (name) VALUES (?1)", ["example"])?;
transaction.commit()?;
```

`rusqlite` blocks the calling thread. From an Actix handler, run database work
through `web::block`, which moves it to Actix's blocking thread pool so a slow
query or a busy lock does not stall the async workers:

```rust
use actix_web::{HttpResponse, error, web};

use crate::clients::database::{DatabaseError, connect_database, sqlite_path};

async fn create_item(name: web::Json<String>) -> actix_web::Result<HttpResponse> {
    let name = name.into_inner();
    web::block(move || -> Result<(), DatabaseError> {
        let mut connection = connect_database(&sqlite_path())?;
        let transaction = connection.transaction()?;
        transaction.execute("INSERT INTO example_items (name) VALUES (?1)", [&name])?;
        transaction.commit()?;
        Ok(())
    })
    .await?
    .map_err(error::ErrorInternalServerError)?;
    Ok(HttpResponse::Created().finish())
}
```

Each connection enables foreign keys. `health_check(&connection)` runs a small
query without applying the schema. `make check` exercises real temporary
database files: changes that persist across connections, transaction commit
and rollback, foreign keys, lock release on close, and the blocking-pool
pattern.

## Storage and deployment

The default data directory, `.env` and SQLite files are excluded from Git and
Docker build contexts. Add equivalent exclusions for custom paths. The runtime
image runs as the `app` user in `/app`, so the default path resolves to
`/app/data/app.sqlite3`. Container filesystems are ephemeral unless the
application owner mounts persistent storage there, writable by that user; this
scaffold does not provision volumes or distributed replication. The SQLite
client is intended for local file storage and is not a Cloudflare D1 binding.
No database server process is needed.
