# MySQL operations

This service includes an async MySQL client built on
[sqlx](https://github.com/launchbadge/sqlx) and an initial SQL seed.
Application code chooses when to use them; the generated routes do not query
the database.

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

Run `make install`. `database_url()` in `src/clients/database.rs` reads
`DATABASE_URL` from the process environment and falls back to
`mysql://app:app@127.0.0.1:3306/app`. The URL is
`mysql://user:password@host:port/database`, with reserved characters in the
user or password percent-encoded. The service does not load `.env` files:
`.env.example` documents the variable, so export it in your shell or set it in
the container environment. Reading the URL and creating the pool open no
connection; the first query does.

MySQL 8's first login for a user, and the first after each server restart,
needs either TLS or the server's RSA public key. The client never fetches that
key from the server, because anyone on the network path could substitute their
own, and the driver cannot be given a trusted key. It connects over TLS
instead, checking the server certificate against a CA you supply. MySQL 8.4
generates a CA and server certificate on first start; read the CA directly from
the disposable container:

```bash
docker exec {{ service_name }}-mysql cat /var/lib/mysql/ca.pem > mysql-ca.pem
```

Read it again if you recreate the container.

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

Create one pool when the service starts, inside the Actix runtime, check it,
share it with the handlers, and close it when the server stops:

```rust
use actix_web::{App, HttpServer, web};

use crate::clients::database::{
    DatabaseTls, close_pool, create_pool, database_url, health_check,
};

#[actix_web::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let tls = DatabaseTls::VerifyCa(std::fs::read("mysql-ca.pem")?);
    let pool = create_pool(&database_url(), tls)?;
    health_check(&pool).await?;
    let data = web::Data::new(pool.clone());
    HttpServer::new(move || App::new().app_data(data.clone()))
        .bind("0.0.0.0:8080")?
        .run()
        .await?;
    close_pool(&pool).await;
    Ok(())
}
```

Single statements commit on their own. Group statements that must succeed
together in `transaction(&pool, work)`, which commits when `work` returns `Ok`
and rolls back when it returns `Err`:

```rust
use sqlx::MySqlPool;

use crate::clients::database::{DatabaseError, transaction};

async fn add_item(pool: &MySqlPool, name: &str) -> Result<(), DatabaseError> {
    transaction(pool, async |connection| {
        sqlx::query("INSERT INTO example_items (name) VALUES (?)")
            .bind(name)
            .execute(&mut *connection)
            .await?;
        Ok(())
    })
    .await
}
```

Pass values with `.bind`; never build SQL from them. The pool rolls back any
transaction a connection still has open when it comes back, so unfinished work
is discarded rather than committed by the next caller.
`health_check(&pool)` runs `SELECT VERSION()` without applying the schema and
returns the server version. `make check` tests URL handling, the driver options
and the pool without a server.

## Storage and deployment

`.env` is excluded from Git and Docker build contexts because `DATABASE_URL`
holds the database password; supply it to deployed containers from a secret
store. This scaffold does not provision a MySQL server, volume, backups or
certificates. `DatabaseTls::VerifyCa` checks the certificate against the CA
but not the host name, which suits MySQL's generated certificates. For deployed
services, use a certificate issued for the server's host name and
`DatabaseTls::VerifyIdentity`. `DatabaseTls::Disabled` sends queries
unencrypted and works only for logins that need no RSA key, such as a user
whose password the server has already cached since its last restart.
