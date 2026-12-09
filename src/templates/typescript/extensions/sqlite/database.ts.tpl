import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { DatabaseSync } from "node:sqlite";

export type DatabaseClient = DatabaseSync;

export function openDatabase(path: string): DatabaseClient {
  mkdirSync(dirname(path), { recursive: true });
  return new DatabaseSync(path, { enableForeignKeyConstraints: true });
}

export async function withDatabase<T>(
  path: string,
  run: (database: DatabaseClient) => T | Promise<T>,
): Promise<T> {
  const database = openDatabase(path);
  try {
    return await run(database);
  } finally {
    database.close();
  }
}

export function transaction<T>(database: DatabaseClient, work: () => T): T {
  database.exec("BEGIN");
  try {
    const result = work();
    database.exec("COMMIT");
    return result;
  } catch (error) {
    database.exec("ROLLBACK");
    throw error;
  }
}

interface DatabaseHealth {
  status: "ok";
  database: "sqlite";
}

export function healthCheck(database: DatabaseClient): DatabaseHealth {
  database.prepare("SELECT 1").get();
  return { status: "ok", database: "sqlite" };
}
