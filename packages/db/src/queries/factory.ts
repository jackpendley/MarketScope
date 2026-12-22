// The system factory's results (MS-109, Addendum AJ): the funnel of each slate's latest run, and its best systems.

import { sql, type SQL } from "drizzle-orm";
import type { Database } from "../client";

export type FactorySlate = "prices" | "openers" | "closing";
export type FactoryStage = "scored" | "passed" | "validated";

export type FactoryFamily = {
  systems: number;
  passed: number;
  kept: number;
  validated: number;
  best_estimate: number;
};

/** The funnel, as the research job wrote it (factory/run.py `evaluate`). */
export type FactoryInfo = {
  games: number;
  games_early: number;
  generated: number;
  systems: number;
  threshold: number | null;
  passed: number;
  luck_passed: number | null;
  above_2: number;
  luck_above_2: number;
  luck_above_2_high: number;
  best_t: number;
  luck_best_t_high: number;
  kept: number;
  validated: number;
  average: number;
  top_early: number;
  top_later: number;
  families: Record<string, FactoryFamily>;
  synthetic?: boolean;
};

export type FactoryRunRow = {
  id: number;
  slate: FactorySlate;
  ranAt: string;
  gitCommit: string;
  through: string;
  info: FactoryInfo;
};

export type FactorySystemRow = {
  id: string;
  slate: FactorySlate;
  family: string;
  market: "spreads" | "totals";
  source: string;
  hours: number | null;
  conditions: string[];
  gamesEarly: number;
  early: number;
  gamesLater: number;
  later: number;
  bets: number;
  mean: number;
  se: number;
  estimate: number;
  stage: FactoryStage;
};

export type FactoryFilter = {
  slate?: string;
  family?: string;
  market?: string;
  stage?: string;
  /** Words that must all appear among the conditions. */
  q?: string;
  limit?: number;
  offset?: number;
};

const ISO = (column: string) =>
  sql.raw(`to_char(${column} AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')`);
const LATEST = sql`SELECT DISTINCT ON (slate) id FROM factory_runs ORDER BY slate, ran_at DESC, id DESC`;
const COLUMNS = sql.raw(`s.id, r.slate, s.family, s.market, s.source, s.hours, s.conditions,
  s.games_early AS "gamesEarly", s.early, s.games_later AS "gamesLater", s.later, s.bets, s.mean, s.se, s.estimate,
  s.stage`);

/** Each slate's latest run. */
export async function latestFactoryRuns(db: Database): Promise<FactoryRunRow[]> {
  const rows = await db.execute<FactoryRunRow>(sql`
    SELECT id, slate, ${ISO("ran_at")} AS "ranAt", git_commit AS "gitCommit", ${ISO("through")} AS through, info
    FROM factory_runs WHERE id IN (${LATEST})
    ORDER BY array_position(ARRAY['prices', 'openers', 'closing'], slate)`);
  return rows.map((r) => ({ ...r, id: Number(r.id) }));
}

function where(f: FactoryFilter): SQL {
  const parts: SQL[] = [sql`s.run_id IN (${LATEST})`];
  if (f.slate) parts.push(sql`r.slate = ${f.slate}`);
  if (f.family) parts.push(sql`s.family = ${f.family}`);
  if (f.market) parts.push(sql`s.market = ${f.market}`);
  if (f.stage) parts.push(sql`s.stage = ${f.stage}`);
  for (const word of (f.q ?? "").split(/\s+/).filter(Boolean).slice(0, 8))
    parts.push(
      sql`strpos(lower(array_to_string(s.conditions, ' ') || ' ' || s.source), ${word.toLowerCase()}) > 0`,
    );
  return sql.join(parts, sql` AND `);
}

/** Systems from the latest runs, best shrunk estimate first, and how many match. */
export async function listFactorySystems(
  db: Database,
  filter: FactoryFilter = {},
): Promise<{ rows: FactorySystemRow[]; total: number }> {
  const match = where(filter);
  const [rows, count] = await Promise.all([
    db.execute<FactorySystemRow>(sql`
      SELECT ${COLUMNS} FROM factory_systems s JOIN factory_runs r ON r.id = s.run_id WHERE ${match}
      ORDER BY s.estimate DESC, s.id LIMIT ${filter.limit ?? 50} OFFSET ${filter.offset ?? 0}`),
    db.execute<{ n: number }>(sql`
      SELECT count(*)::int AS n FROM factory_systems s JOIN factory_runs r ON r.id = s.run_id WHERE ${match}`),
  ]);
  return { rows: [...rows], total: Number(count[0]?.n ?? 0) };
}

export async function getFactorySystem(db: Database, id: string): Promise<FactorySystemRow | null> {
  const rows = await db.execute<FactorySystemRow>(sql`
    SELECT ${COLUMNS} FROM factory_systems s JOIN factory_runs r ON r.id = s.run_id WHERE s.id = ${id}`);
  return rows[0] ?? null;
}
