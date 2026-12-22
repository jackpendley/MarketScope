// The web app's database client (MS-097, ADR-110): node-postgres instead of postgres.js.
//
// postgres.js pipelines: it sends the next query on a connection before the last one has answered.
// Supabase's transaction pooler (port 6543) may give the server connection to another client as soon
// as one query finishes, so the rest of a pipelined query can reach a connection that never saw its
// start. The reply then never comes, and the request hung until Vercel killed it after 300 seconds.
// node-postgres sends one query per connection at a time, and has the timeouts postgres.js lacks.
//
// The collector and scripts keep createDb(): they use the session pooler, where pipelining is safe.

import type { SQL } from "drizzle-orm";
import { drizzle, type NodePgDatabase } from "drizzle-orm/node-postgres";
import pg from "pg";
import type { Database } from "./client";
import * as schema from "./schema";

export interface PooledDbOptions {
  /** Connections per server process. More than one, so a page's queries can run side by side. */
  max?: number;
  /** Give up waiting for a connection after this long. */
  connectTimeoutMs?: number;
  /** Give up on a query after this long. */
  queryTimeoutMs?: number;
  /** Close a connection unused for this long. */
  idleTimeoutMs?: number;
  /** Report queries slower than this (`onSlowQuery`). */
  slowQueryMs?: number;
  onSlowQuery?: (q: { statement: string; ms: number }) => void;
  /** An idle connection broke. The pool replaces it; without a listener Node would exit. */
  onPoolError?: (err: Error) => void;
}

export function createPooledDb(url: string, options: PooledDbOptions = {}) {
  const pool = new pg.Pool({
    ...poolTarget(url),
    max: options.max ?? 4,
    connectionTimeoutMillis: options.connectTimeoutMs ?? 5_000,
    query_timeout: options.queryTimeoutMs ?? 10_000,
    idleTimeoutMillis: options.idleTimeoutMs ?? 5_000,
  });
  pool.on("error", (err) => options.onPoolError?.(err));
  pool.on("connect", (client) => observe(client, options));

  const db = rowsFromExecute(drizzle({ client: pool, schema, casing: "snake_case" }));
  return { db, pool, close: () => pool.end() };
}

/**
 * Connection settings from a URL. A remote host always gets TLS. `sslmode` is read here and removed
 * from the URL, because node-postgres would treat `require` as "verify the certificate", which
 * fails with Supabase's own certificate authority.
 */
export function poolTarget(url: string): { connectionString: string; ssl: pg.PoolConfig["ssl"] } {
  const parsed = new URL(url);
  const mode = parsed.searchParams.get("sslmode");
  parsed.searchParams.delete("sslmode");
  const local = ["localhost", "127.0.0.1", "::1", "[::1]"].includes(parsed.hostname);
  const ssl =
    mode === "disable" || (mode === null && local)
      ? false
      : { rejectUnauthorized: mode === "verify-ca" || mode === "verify-full" };
  return { connectionString: parsed.toString(), ssl };
}

/** A statement's outline for logs: its first words, never its parameters. */
export const outline = (text: string) => text.replace(/\s+/g, " ").trim().slice(0, 120);

const QUERY_TIMEOUT = "Query read timeout"; // node-postgres's message; it has no error code
export const isQueryTimeout = (err: unknown) =>
  err instanceof Error && err.message === QUERY_TIMEOUT;

/**
 * Time every query on a new connection, and close the connection if a query times out. The server may
 * still be working on that query, so the connection can't be reused. The pool drops it by itself for
 * single queries, but Drizzle's transactions hand their connection back as if nothing went wrong.
 */
function observe(client: pg.PoolClient, { slowQueryMs = 1_000, onSlowQuery }: PooledDbOptions) {
  type Callback = (err: Error | null, res: unknown) => void;
  const query = client.query.bind(client) as (...args: unknown[]) => unknown;
  client.query = ((...args: unknown[]) => {
    const started = performance.now();
    const first = args[0] as string | { text?: string };
    const settle = (err: unknown) => {
      if (isQueryTimeout(err)) void closeClient(client);
      const ms = Math.round(performance.now() - started);
      if (ms >= slowQueryMs)
        onSlowQuery?.({
          statement: outline(typeof first === "string" ? first : (first.text ?? "")),
          ms,
        });
    };
    // The pool passes a callback; a transaction awaits a promise.
    const last = args.at(-1);
    if (typeof last === "function") {
      args[args.length - 1] = (err: Error | null, res: unknown) => {
        settle(err);
        (last as Callback)(err, res);
      };
      return query(...args);
    }
    const result = query(...args) as Promise<unknown>;
    result.then(
      () => settle(null),
      (err: unknown) => settle(err),
    );
    return result;
  }) as typeof client.query;
}

/** `end()` exists on every client, but the pool's type hides it. */
const closeClient = (client: pg.PoolClient) =>
  (client as unknown as pg.Client).end().catch(() => {});

type Executor = Pick<NodePgDatabase<typeof schema>, "execute" | "transaction">;

/**
 * postgres.js returns a query's rows from `execute()`, node-postgres a result object. The query
 * functions expect rows, so return those, inside transactions too.
 */
function rowsFromExecute(source: Executor): Database {
  const execute = source.execute.bind(source);
  const transaction = source.transaction.bind(source);
  return Object.assign(source, {
    execute: async (query: SQL | string) => (await execute(query)).rows,
    transaction: (run: (tx: Database) => Promise<unknown>, config?: never) =>
      transaction((tx) => run(rowsFromExecute(tx)), config),
  }) as unknown as Database;
}
