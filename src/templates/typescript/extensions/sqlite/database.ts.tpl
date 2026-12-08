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
  use: (database: DatabaseClient) => T | Promise<T>,
): Promise<T> {
  const database = openDatabase(path);
  try {
    return await use(database);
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

export function healthCheck(database: DatabaseClient): { status: "ok"; database: "sqlite" } {
  database.prepare("SELECT 1").get();
  return { status: "ok", database: "sqlite" };
}
