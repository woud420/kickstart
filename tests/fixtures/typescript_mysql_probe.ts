// Executed with Bun inside a generated project by test_typescript_mysql.py.
// KICKSTART_TEST_MYSQL_DSN must name a user that can create databases and users;
// KICKSTART_TEST_MYSQL_PUBLIC_KEY_FILE holds the server's trusted RSA public key.
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";

import { createConnection } from "mysql2/promise";
import type { Connection, RowDataPacket } from "mysql2/promise";

import {
  closeDatabasePool,
  connectionOptions,
  createDatabasePool,
  healthCheck,
  transaction,
} from "./src/clients/database.js";
import type { DatabasePool } from "./src/clients/database.js";

const ADMIN_URL = process.env["KICKSTART_TEST_MYSQL_DSN"] ?? "";
const KEY_FILE = process.env["KICKSTART_TEST_MYSQL_PUBLIC_KEY_FILE"];
const SERVER_PUBLIC_KEY = KEY_FILE ? readFileSync(KEY_FILE, "utf8") : undefined;
const SEED = readFileSync("migrations/001_initial.sql", "utf8");
const INSERT = "INSERT INTO example_items (name) VALUES (?)";
const FOUR_BYTE = "committed naïve ✓ 🐬";

async function connect(url: string): Promise<Connection> {
  const options = connectionOptions(url);
  return createConnection({
    host: options.host,
    port: options.port,
    user: options.user,
    password: options.password,
    database: options.database,
    charset: "UTF8MB4_UNICODE_CI",
    ...(SERVER_PUBLIC_KEY ? { serverPublicKey: SERVER_PUBLIC_KEY } : {}),
  });
}

// A fresh session sees only committed work.
async function query(url: string, sql: string, values: Array<string> = []): Promise<Array<RowDataPacket>> {
  const connection = await connect(url);
  try {
    const [rows] = await connection.query<Array<RowDataPacket>>(sql, values);
    return rows;
  } finally {
    await connection.end();
  }
}

async function names(url: string): Promise<Array<string>> {
  return (await query(url, "SELECT name FROM example_items ORDER BY id")).map((row) => String(row["name"]));
}

async function checkKeyIsNeverFetched(url: string, mariadb: boolean): Promise<void> {
  if (mariadb) {
    return;
  }
  const pool = createDatabasePool(url);
  try {
    await assert.rejects(healthCheck(pool), { code: "PUBLIC_KEY_RETRIEVAL_NOT_ALLOWED" });
  } finally {
    await closeDatabasePool(pool);
  }
}

async function checkSeed(url: string, pool: DatabasePool): Promise<void> {
  await pool.query(SEED);
  await pool.query(SEED);
  const table = await query(
    url,
    "SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES " +
      "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'example_items'",
  );
  assert.equal(table.length, 1);
  assert.equal(table[0]?.["ENGINE"], "InnoDB");
  assert.match(String(table[0]?.["TABLE_COLLATION"]), /^utf8mb4/);
}

async function checkTransactions(url: string, pool: DatabasePool): Promise<void> {
  await pool.execute(INSERT, ["autocommitted"]);

  const abandoned = await pool.getConnection();
  await abandoned.beginTransaction();
  await abandoned.execute(INSERT, ["abandoned"]);
  abandoned.release();

  // The reset connection is reused: its prepared statements and character set must still work.
  await transaction(pool, async (connection) => {
    await connection.execute(INSERT, [FOUR_BYTE]);
  });
  await assert.rejects(
    transaction(pool, async (connection) => {
      await connection.execute(INSERT, ["rolled back"]);
      throw new RangeError("abort");
    }),
    RangeError,
  );
  assert.deepEqual(await names(url), ["autocommitted", FOUR_BYTE]);
}

async function checkConstraints(pool: DatabasePool): Promise<void> {
  await assert.rejects(pool.execute("INSERT INTO example_items (name) VALUES (NULL)"), { code: "ER_BAD_NULL_ERROR" });
  await pool.query(
    "CREATE TABLE probe_children (item_id BIGINT UNSIGNED NOT NULL, " +
      "FOREIGN KEY (item_id) REFERENCES example_items (id)) ENGINE=InnoDB",
  );
  await assert.rejects(pool.execute("INSERT INTO probe_children (item_id) VALUES (?)", [999999]), {
    code: "ER_NO_REFERENCED_ROW_2",
  });
}

async function checkHttp(): Promise<void> {
  const { buildApp } = await import("./src/main.js");
  const response = await buildApp().request("/healthz");
  assert.equal(response.status, 200);
}

async function checkDatabase(url: string, user: string): Promise<void> {
  process.env["DATABASE_URL"] = url;
  const { env } = await import("./src/config/env.js");
  const pool = createDatabasePool(env.DATABASE_URL, SERVER_PUBLIC_KEY ? { serverPublicKey: SERVER_PUBLIC_KEY } : {});
  try {
    const health = await healthCheck(pool);
    assert.equal(health.status, "ok");
    assert.equal(health.database, "mysql");
    assert.match(health.version, /^\d/);
    await checkSeed(url, pool);
    await checkTransactions(url, pool);
    await checkConstraints(pool);
    await checkHttp();
    const tables = await query(url, "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()");
    assert.deepEqual(tables.map((row) => String(row["TABLE_NAME"])).sort(), ["example_items", "probe_children"]);
  } finally {
    await closeDatabasePool(pool);
  }
  const deadline = Date.now() + 10_000;
  const count = "SELECT COUNT(*) AS open FROM information_schema.PROCESSLIST WHERE USER = ?";
  while (Number((await query(ADMIN_URL, count, [user]))[0]?.["open"])) {
    assert.ok(Date.now() < deadline, "closeDatabasePool left server connections open");
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
}

const admin = connectionOptions(ADMIN_URL);
const name = `probe_${randomBytes(6).toString("hex")}`;
const password = `p@ss:/?#%${randomBytes(8).toString("hex")}`;
const url = `mysql://${encodeURIComponent(name)}:${encodeURIComponent(password)}@${admin.host}:${admin.port}/${name}`;
await query(ADMIN_URL, `CREATE DATABASE \`${name}\` CHARACTER SET utf8mb4`);
await query(ADMIN_URL, `CREATE USER '${name}'@'%' IDENTIFIED BY ?`, [password]);
try {
  await query(ADMIN_URL, `GRANT ALL PRIVILEGES ON \`${name}\`.* TO '${name}'@'%'`);
  const [server] = await query(ADMIN_URL, "SELECT VERSION() AS version");
  const mariadb = String(server?.["version"]).includes("MariaDB");
  // A fresh MySQL account takes the RSA path until the server caches its credentials.
  if (!mariadb) {
    const plugin = await query(ADMIN_URL, "SELECT plugin FROM mysql.user WHERE user = ?", [name]);
    assert.deepEqual(plugin.map((row) => row["plugin"]), ["caching_sha2_password"]);
  }
  await checkKeyIsNeverFetched(url, mariadb);
  await checkDatabase(url, name);
} finally {
  await query(ADMIN_URL, `DROP USER IF EXISTS '${name}'@'%'`);
  await query(ADMIN_URL, `DROP DATABASE IF EXISTS \`${name}\``);
}
console.log(`typescript mysql probe passed on ${process.versions.bun ? `Bun ${process.versions.bun}` : "Node"}`);
