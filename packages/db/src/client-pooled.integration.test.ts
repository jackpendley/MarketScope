import { sql } from "drizzle-orm";
import { afterEach, describe, expect, it } from "vitest";
import { createPooledDb, poolTarget, type PooledDbOptions } from "./client-pooled";
import { TEST_DATABASE_URL } from "./testing";

const root = (err: unknown): string => {
  const cause = (err as { cause?: unknown }).cause;
  return cause ? root(cause) : (err as Error).message;
};

describe("createPooledDb", () => {
  let open: ReturnType<typeof createPooledDb>[] = [];
  const connect = (options: PooledDbOptions) => {
    const client = createPooledDb(TEST_DATABASE_URL, options);
    open.push(client);
    return client;
  };
  afterEach(async () => {
    await Promise.all(open.map((c) => c.close()));
    open = [];
  });

  it("returns rows from execute, inside transactions and nested ones too", async () => {
    const { db } = connect({ max: 1 });
    expect(await db.execute(sql`SELECT 1 AS n`)).toEqual([{ n: 1 }]);
    const inner = await db.transaction(async (tx) => [
      await tx.execute(sql`SELECT 2 AS n`),
      await tx.transaction((t2) => t2.execute(sql`SELECT 3 AS n`)),
    ]);
    expect(inner).toEqual([[{ n: 2 }], [{ n: 3 }]]);
  });

  it("answers mixed queries started together on one connection", async () => {
    const { db } = connect({ max: 1 });
    const rows = await Promise.all([
      db.execute(sql`SELECT 1 AS n`),
      db.execute(sql`SELECT ${2}::int AS n`),
      db.execute(sql`SELECT 3 AS n`),
    ]);
    expect(rows).toEqual([[{ n: 1 }], [{ n: 2 }], [{ n: 3 }]]);
  });

  it("rolls a failed transaction back", async () => {
    const { db } = connect({ max: 1 });
    await db.execute(sql`CREATE TEMP TABLE t (n int)`);
    await expect(
      db.transaction(async (tx) => {
        await tx.execute(sql`INSERT INTO t VALUES (1)`);
        throw new Error("stop");
      }),
    ).rejects.toThrow("stop");
    expect(await db.execute(sql`SELECT * FROM t`)).toEqual([]);
  });

  it("gives up on a slow query, reports it, and answers the next one", async () => {
    const slow: string[] = [];
    const { db } = connect({
      max: 1,
      queryTimeoutMs: 150,
      slowQueryMs: 100,
      onSlowQuery: (q) => slow.push(q.statement),
    });
    const secret = "do-not-log";
    const err = await db.execute(sql`SELECT pg_sleep(1), ${secret}::text`).catch((e) => e);
    expect(root(err)).toBe("Query read timeout");
    expect(slow).toEqual(["SELECT pg_sleep(1), $1::text"]);
    expect(await db.execute(sql`SELECT 1 AS n`)).toEqual([{ n: 1 }]);
  });

  it("does not reuse a connection whose transaction timed out", async () => {
    const { db } = connect({ max: 1, queryTimeoutMs: 150 });
    const pid = () => db.execute<{ pid: number }>(sql`SELECT pg_backend_pid() AS pid`);
    const [before] = await pid();
    await expect(db.transaction((tx) => tx.execute(sql`SELECT pg_sleep(1)`))).rejects.toThrow();
    const [after] = await pid();
    expect(after!.pid).not.toBe(before!.pid);
  });

  it("gives up waiting when every connection is busy", async () => {
    const { db } = connect({ max: 1, connectTimeoutMs: 100, queryTimeoutMs: 2_000 });
    const busy = db.execute(sql`SELECT pg_sleep(0.4)`);
    const err = await db.execute(sql`SELECT 1`).catch((e) => e);
    expect(root(err)).toMatch(/timeout exceeded when trying to connect/);
    await busy;
  });
});

describe("poolTarget", () => {
  const ssl = (url: string) => poolTarget(url).ssl;
  it("encrypts remote connections and not local ones", () => {
    expect(ssl("postgres://localhost:5432/x")).toBe(false);
    expect(ssl("postgres://db.example.com:6543/x")).toEqual({ rejectUnauthorized: false });
  });
  it("honors sslmode without passing it on", () => {
    const remote = poolTarget("postgres://db.example.com/x?sslmode=require");
    expect(remote.ssl).toEqual({ rejectUnauthorized: false });
    expect(remote.connectionString).not.toContain("sslmode");
    expect(ssl("postgres://db.example.com/x?sslmode=verify-full")).toEqual({
      rejectUnauthorized: true,
    });
    expect(ssl("postgres://db.example.com/x?sslmode=disable")).toBe(false);
  });
});
