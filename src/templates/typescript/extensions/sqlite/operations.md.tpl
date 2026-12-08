# SQLite operations

This service includes a SQLite client and an initial SQL seed. Application code
chooses when to use them; the health routes do not query the database.

## Configuration and local development

Run `make install`, copy `.env.example` to `.env` and set `SQLITE_PATH` if needed.
The default is `data/app.sqlite3`, relative to the process working directory.
`env.SQLITE_PATH` in `src/config/env.ts` reads the value, and Bun loads `.env`
when it runs the service. The client creates missing parent directories when a
connection is opened; generation and imports do not create a database.

The client uses `node:sqlite`, the synchronous SQLite module built into both
runtimes this project uses: Bun runs the service and Node.js 22.13 or later runs
the Vitest suite. No npm package or native build is needed. Each statement
blocks the event loop while it runs, so keep queries short.

Apply the user-owned starter migration explicitly from the project root:

```bash
bun -e 'import { readFileSync } from "node:fs";
import { withDatabase } from "./src/clients/database.ts";
import { env } from "./src/config/env.ts";
await withDatabase(env.SQLITE_PATH, (database) =>
  database.exec(readFileSync("migrations/001_initial.sql", "utf8")));'
```

The seed creates `example_items`. It is not an automatic migration runner or
version ledger. Review and evolve it for the application before production.

Use scoped connections, parameterized statements and explicit transactions:

```typescript
import { transaction, withDatabase } from "./clients/database.js";
import { env } from "./config/env.js";

await withDatabase(env.SQLITE_PATH, (database) => {
  const insert = database.prepare("INSERT INTO example_items (name) VALUES (?)");
  transaction(database, () => {
    insert.run("first example");
    insert.run("second example");
  });
});
```

`withDatabase` enables foreign keys and closes the connection on success or
failure; `openDatabase` returns a connection the caller closes. Statements
outside `transaction` commit on their own, in SQLite's autocommit mode.
`transaction` runs synchronous work between `BEGIN` and `COMMIT` and rolls back
when the work throws. Closing a connection does not commit an unfinished
transaction. `healthCheck(database)` runs a small query without applying the
schema. `make check` exercises real temporary databases, including persistence,
rollback, foreign keys and connection cleanup.

## Storage and deployment

The default data directory, `.env` and SQLite files are excluded from Git and
Docker build contexts. Add equivalent exclusions for custom paths. The
Dockerfile creates `/app/data` for the `bun` user, but container filesystems
are ephemeral unless the application owner mounts persistent storage there;
this scaffold does not provision volumes or distributed replication. The
SQLite client is intended for local file storage and is not a Cloudflare D1
binding. No database server process is needed.
