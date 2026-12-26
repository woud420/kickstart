import { createPool } from "mysql2/promise";
import type { Pool, PoolOptions } from "mysql2/promise";
import { z } from "zod";

export const DEFAULT_PORT = 3306;

export type DatabasePool = Pool;
export type DatabaseSecurity = Pick<PoolOptions, "ssl" | "serverPublicKey">;

interface TransactionConnection {
  beginTransaction(): Promise<void>;
  commit(): Promise<void>;
  rollback(): Promise<void>;
  release(): void;
  destroy(): void;
}

const URL_SHAPE = "expected a URL like mysql://user:password@host:3306/database";

export class ConnectionOptions {
  readonly host: string;
  readonly port: number;
  readonly user: string;
  readonly database: string;
  // Private and exposed through a getter, so logging or serializing the options leaves it out.
  readonly #password: string;

  constructor(host: string, port: number, user: string, password: string, database: string) {
    this.host = host;
    this.port = port;
    this.user = user;
    this.#password = password;
    this.database = database;
  }

  get password(): string {
    return this.#password;
  }
}

export function connectionOptions(databaseUrl: string): ConnectionOptions {
  let url: URL;
  let user: string;
  let password: string;
  let database: string;
  try {
    url = new URL(databaseUrl);
    user = decodeURIComponent(url.username);
    password = decodeURIComponent(url.password);
    database = decodeURIComponent(url.pathname.slice(1));
  } catch {
    // Parse errors carry the URL, which holds the password.
    throw new Error(URL_SHAPE);
  }
  const host = url.hostname.replace(/^\[(.*)\]$/, "$1");
  if (url.protocol !== "mysql:" || !host || !database) {
    throw new Error(URL_SHAPE);
  }
  const port = url.port ? Number(url.port) : DEFAULT_PORT;
  return new ConnectionOptions(host, port, user, password, database);
}

export function createDatabasePool(databaseUrl: string, security: DatabaseSecurity = {}): DatabasePool {
  const options = connectionOptions(databaseUrl);
  return createPool({
    host: options.host,
    port: options.port,
    user: options.user,
    password: options.password,
    database: options.database,
    charset: "UTF8MB4_UNICODE_CI",
    resetOnRelease: true,
    ...security,
  });
}

export async function closeDatabasePool(pool: Pick<DatabasePool, "end">): Promise<void> {
  await pool.end();
}

export async function transaction<Connection extends TransactionConnection, Result>(
  pool: { getConnection(): Promise<Connection> },
  work: (connection: Connection) => Promise<Result>,
): Promise<Result> {
  const connection = await pool.getConnection();
  let reusable = false;
  try {
    await connection.beginTransaction();
    try {
      const result = await work(connection);
      await connection.commit();
      reusable = true;
      return result;
    } catch (error) {
      reusable = await connection.rollback().then(
        () => true,
        () => false,
      );
      throw error;
    }
  } finally {
    if (reusable) {
      connection.release();
    } else {
      connection.destroy();
    }
  }
}

const versionRows = z.tuple([z.object({ version: z.string() })]);

interface DatabaseHealth {
  status: "ok";
  database: "mysql";
  version: string;
}

export async function healthCheck(pool: {
  query(sql: string): Promise<[unknown, unknown]>;
}): Promise<DatabaseHealth> {
  const [rows] = await pool.query("SELECT VERSION() AS version");
  const [{ version }] = versionRows.parse(rows);
  return { status: "ok", database: "mysql", version };
}
