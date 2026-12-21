import { inspect } from "node:util";

import { createPool } from "mysql2/promise";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  closeDatabasePool,
  connectionOptions,
  createDatabasePool,
  healthCheck,
  transaction,
} from "../src/clients/database.js";

vi.mock("mysql2/promise", () => ({ createPool: vi.fn(() => ({})) }));

const LOCAL_URL = "mysql://app:app@127.0.0.1:3306/app";

function fakeConnection(failing: { begin?: boolean; commit?: boolean; rollback?: boolean } = {}) {
  const calls: Array<string> = [];
  const step = (name: string, fails = false) => async () => {
    calls.push(name);
    if (fails) {
      throw new Error(`${name} failed`);
    }
  };
  const connection = {
    beginTransaction: step("begin", failing.begin),
    commit: step("commit", failing.commit),
    rollback: step("rollback", failing.rollback),
    release: () => {
      calls.push("release");
    },
    destroy: () => {
      calls.push("destroy");
    },
  };
  return { calls, connection, pool: { getConnection: async () => connection } };
}

describe("mysql connection options", () => {
  it("decodes the URL into driver options", () => {
    const options = connectionOptions("mysql://us%40er:p%40ss%3A%2F%3F%23@db.internal:3307/orders%2Dapp");

    expect(options).toMatchObject({ host: "db.internal", port: 3307, user: "us@er", database: "orders-app" });
    expect(options.password).toBe("p@ss:/?#");
  });

  it("defaults the port and accepts IPv6 hosts", () => {
    expect(connectionOptions("mysql://app@[::1]/app")).toMatchObject({ host: "::1", port: 3306, user: "app" });
  });

  it("keeps the password out of logs and serialization", () => {
    const options = connectionOptions("mysql://app:hunter2-secret@127.0.0.1/app");

    expect(JSON.stringify(options)).not.toContain("hunter2-secret");
    expect(inspect(options)).not.toContain("hunter2-secret");
    expect(Object.keys(options)).not.toContain("password");
  });

  it.each([
    "postgres://app:hunter2-secret@127.0.0.1:5432/app",
    "mysql://app:hunter2-secret@127.0.0.1:3306/",
    "mysql:///app",
    "mysql://app:hunter2-secret%@127.0.0.1/app",
    "not a url hunter2-secret",
  ])("rejects %s without echoing it", (url) => {
    expect(() => connectionOptions(url)).toThrow(/^expected a URL like mysql:\/\/user:password@host:3306\/database$/);
  });
});

describe("mysql configuration", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("reads DATABASE_URL without creating a pool", async () => {
    vi.stubEnv("DATABASE_URL", "mysql://reader:secret@db.internal:3306/reports");
    const { env } = await import("../src/config/env.js");

    expect(env.DATABASE_URL).toBe("mysql://reader:secret@db.internal:3306/reports");
    expect(createPool).not.toHaveBeenCalled();
  });

  it("defaults DATABASE_URL to the local server", async () => {
    vi.stubEnv("DATABASE_URL", undefined);
    const { env } = await import("../src/config/env.js");

    expect(env.DATABASE_URL).toBe(LOCAL_URL);
  });
});

describe("mysql pool", () => {
  afterEach(() => {
    vi.mocked(createPool).mockClear();
  });

  it("passes the decoded options, utf8mb4 and connection reset to the driver", () => {
    createDatabasePool(LOCAL_URL);

    expect(createPool).toHaveBeenCalledWith({
      host: "127.0.0.1",
      port: 3306,
      user: "app",
      password: "app",
      database: "app",
      charset: "UTF8MB4_UNICODE_CI",
      resetOnRelease: true,
    });
  });

  it("passes TLS or a trusted server key and never enables key retrieval", () => {
    const serverPublicKey = "-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----\n";
    createDatabasePool(LOCAL_URL, { ssl: { rejectUnauthorized: true }, serverPublicKey });

    const options = vi.mocked(createPool).mock.calls[0]?.[0];
    expect(options).toMatchObject({ ssl: { rejectUnauthorized: true }, serverPublicKey });
    expect(options).not.toHaveProperty("allowPublicKeyRetrieval");
  });

  it("reports health from the server version and closes the pool", async () => {
    const end = vi.fn(async () => undefined);
    const query = vi.fn(async (): Promise<[unknown, unknown]> => [[{ version: "8.4.13" }], []]);

    expect(await healthCheck({ query })).toEqual({ status: "ok", database: "mysql", version: "8.4.13" });
    expect(query).toHaveBeenCalledWith("SELECT VERSION() AS version");
    await closeDatabasePool({ end });
    expect(end).toHaveBeenCalledOnce();
  });

  it("rejects a health result without a version", async () => {
    const query = vi.fn(async (): Promise<[unknown, unknown]> => [[], []]);

    await expect(healthCheck({ query })).rejects.toThrow();
  });
});

describe("mysql transaction", () => {
  it("commits, returns the result and releases the connection", async () => {
    const { calls, connection, pool } = fakeConnection();

    expect(await transaction(pool, async (used) => (used === connection ? "done" : "wrong"))).toBe("done");
    expect(calls).toEqual(["begin", "commit", "release"]);
  });

  it("rolls back, releases the connection and rethrows when the work throws", async () => {
    const { calls, pool } = fakeConnection();

    await expect(
      transaction(pool, async () => {
        throw new Error("abort");
      }),
    ).rejects.toThrow("abort");
    expect(calls).toEqual(["begin", "rollback", "release"]);
  });

  it("rolls back when the commit fails", async () => {
    const { calls, pool } = fakeConnection({ commit: true });

    await expect(transaction(pool, async () => "unsaved")).rejects.toThrow("commit failed");
    expect(calls).toEqual(["begin", "commit", "rollback", "release"]);
  });

  it("destroys the connection when it cannot roll back", async () => {
    const { calls, pool } = fakeConnection({ rollback: true });

    await expect(
      transaction(pool, async () => {
        throw new Error("abort");
      }),
    ).rejects.toThrow("abort");
    expect(calls).toEqual(["begin", "rollback", "destroy"]);
  });

  it("destroys the connection when the transaction cannot start", async () => {
    const { calls, pool } = fakeConnection({ begin: true });

    await expect(transaction(pool, async () => "never")).rejects.toThrow("begin failed");
    expect(calls).toEqual(["begin", "destroy"]);
  });
});
