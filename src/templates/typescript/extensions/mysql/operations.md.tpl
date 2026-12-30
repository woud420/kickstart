# MySQL operations

This service includes a MySQL client built on
[mysql2](https://github.com/sidorares/node-mysql2) and an initial SQL seed.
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
the user or password percent-encoded. `env.DATABASE_URL` in
`src/config/env.ts` reads it from the environment; Bun also loads `.env`.
Loading the configuration and creating the pool open no connection; the first
query does.

MySQL 8's first login for a user sends the password encrypted with the
server's RSA public key unless the connection uses TLS. The client never fetches
that key from the server, because anyone on the network path could substitute
their own. For this disposable container, read the key directly:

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

Create one pool when the service starts, check it, and close it when the
service stops:

```typescript
import { readFileSync } from "node:fs";

import { closeDatabasePool, createDatabasePool, healthCheck } from "./clients/database.js";
import { env } from "./config/env.js";

const pool = createDatabasePool(env.DATABASE_URL, {
  serverPublicKey: readFileSync("mysql-public-key.pem", "utf8"),
});
await healthCheck(pool);
process.once("SIGTERM", () => void closeDatabasePool(pool));
```

Single statements commit on their own. Group statements that must succeed
together in `transaction(pool, work)`, which commits when `work` resolves and
rolls back when it throws:

```typescript
import { transaction } from "./clients/database.js";

await transaction(pool, async (connection) => {
  await connection.execute("INSERT INTO example_items (name) VALUES (?)", ["local example"]);
});
```

Pass values as parameters (`?`); never build SQL from them. Do not start a
transaction on a pooled connection yourself: the pool resets every connection
it gets back, so an unfinished transaction is rolled back, not committed.
`healthCheck(pool)` runs `SELECT VERSION()` without applying the schema.
`make check` tests these helpers with fakes and needs no server.

## Storage and deployment

`.env` is excluded from Git and Docker build contexts because `DATABASE_URL`
holds the database password; supply it to deployed containers from a secret
store. This scaffold does not provision a MySQL server, volume, backups or TLS
settings. For deployed services, connect over TLS with
`createDatabasePool(url, { ssl: { ca, rejectUnauthorized: true, verifyIdentity: true } })`
and a `DATABASE_URL` host name that the server's certificate covers. mysql2
leaves `verifyIdentity` off by default, and without it accepts any certificate
the CA signed, whichever server it was issued to. A pinned public key protects
the login password on an unencrypted connection, while queries and results
remain unencrypted. Obtain the key through a trusted channel.
