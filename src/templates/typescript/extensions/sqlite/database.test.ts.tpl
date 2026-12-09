import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  healthCheck,
  openDatabase,
  transaction,
  withDatabase,
} from "../src/clients/database.js";
import type { DatabaseClient } from "../src/clients/database.js";

const migration = readFileSync(new URL("../migrations/001_initial.sql", import.meta.url), "utf8");

function itemNames(database: DatabaseClient): Array<unknown> {
  return database
    .prepare("SELECT name FROM example_items ORDER BY id")
    .all()
    .map((row) => row.name);
}

describe("sqlite database client", () => {
  let directory: string;

  beforeEach(() => {
    directory = mkdtempSync(join(tmpdir(), "sqlite-test-"));
  });

  afterEach(() => {
    rmSync(directory, { recursive: true, force: true });
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("keeps created, updated and deleted rows after reopening the file", async () => {
    const path = join(directory, "nested", "app.sqlite3");
    expect(existsSync(path)).toBe(false);

    await withDatabase(path, (database) => {
      database.exec(migration);
      const insert = database.prepare("INSERT INTO example_items (name) VALUES (?)");
      insert.run("first");
      insert.run("second");
      database.prepare("UPDATE example_items SET name = ? WHERE name = ?").run("renamed", "first");
      database.prepare("DELETE FROM example_items WHERE name = ?").run("second");
      expect(healthCheck(database)).toEqual({ status: "ok", database: "sqlite" });
    });

    await withDatabase(path, (database) => {
      expect(itemNames(database)).toEqual(["renamed"]);
    });
  });

  it("commits a transaction and rolls it back when the work throws", async () => {
    const path = join(directory, "app.sqlite3");
    await withDatabase(path, (database) => {
      database.exec(migration);
      const insert = database.prepare("INSERT INTO example_items (name) VALUES (?)");
      transaction(database, () => insert.run("kept"));
      expect(() =>
        transaction(database, () => {
          insert.run("discarded");
          throw new Error("abort");
        }),
      ).toThrow("abort");
    });

    await withDatabase(path, (database) => {
      expect(itemNames(database)).toEqual(["kept"]);
    });
  });

  it("does not save an unfinished transaction when the connection closes", async () => {
    const path = join(directory, "app.sqlite3");
    await withDatabase(path, (database) => {
      database.exec(migration);
      database.exec("BEGIN");
      database.prepare("INSERT INTO example_items (name) VALUES (?)").run("unfinished");
    });

    await withDatabase(path, (database) => {
      expect(itemNames(database)).toEqual([]);
    });
  });

  it("enforces foreign keys on every connection", async () => {
    const path = join(directory, "app.sqlite3");
    for (const _ of [1, 2]) {
      await withDatabase(path, (database) => {
        database.exec(migration);
        database.exec(
          "CREATE TABLE IF NOT EXISTS child (item_id INTEGER REFERENCES example_items(id))",
        );
        expect(() => database.prepare("INSERT INTO child VALUES (?)").run(999)).toThrow(
          /FOREIGN KEY/,
        );
      });
    }
  });

  it("closes the connection after success, async work and failure", async () => {
    const path = join(directory, "app.sqlite3");
    const opened: Array<DatabaseClient> = [];
    await withDatabase(path, (database) => opened.push(database));
    await withDatabase(path, async (database) => {
      await Promise.resolve();
      opened.push(database);
      healthCheck(database);
    });
    await expect(
      withDatabase(path, (database) => {
        opened.push(database);
        throw new Error("query failed");
      }),
    ).rejects.toThrow("query failed");

    expect(opened).toHaveLength(3);
    for (const database of opened) {
      expect(() => database.prepare("SELECT 1")).toThrow();
    }
  });

  it("refuses to open a directory as a database file", () => {
    expect(() => openDatabase(directory)).toThrow();
  });

  it("reads SQLITE_PATH without opening a database", async () => {
    const path = join(directory, "configured.sqlite3");
    vi.stubEnv("SQLITE_PATH", path);
    const { env } = await import("../src/config/env.js");

    expect(env.SQLITE_PATH).toBe(path);
    expect(existsSync(path)).toBe(false);
  });

  it("defaults SQLITE_PATH to the local data directory", async () => {
    vi.stubEnv("SQLITE_PATH", undefined);
    const { env } = await import("../src/config/env.js");

    expect(env.SQLITE_PATH).toBe("data/app.sqlite3");
  });
});
