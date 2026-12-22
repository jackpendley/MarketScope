import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { factoryRuns, factorySystems } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import { getFactorySystem, latestFactoryRuns, listFactorySystems } from "./factory";

const { db, sql, close } = openTestDb();
afterAll(() => close());

// Synthetic systems (not real results).
const system = (runId: number, over: Partial<typeof factorySystems.$inferInsert>) => ({
  id: "a1",
  runId,
  family: "price",
  market: "spreads",
  source: "best",
  hours: 24,
  conditions: ["home", "underdog"],
  gamesEarly: 60,
  early: 0.02,
  gamesLater: 40,
  later: 0.01,
  bets: 100,
  mean: 0.016,
  se: 0.01,
  estimate: 0.004,
  stage: "scored",
  ...over,
});

async function run(slate: string, ranAt: string) {
  const [row] = await db
    .insert(factoryRuns)
    .values({ slate, ranAt, gitCommit: "abc1234", through: ranAt, info: { systems: 3 } })
    .returning({ id: factoryRuns.id });
  return Number(row!.id);
}

describe("system factory", () => {
  beforeEach(async () => {
    await resetDatabase(sql);
    const old = await run("prices", "2026-12-20T12:00:00Z");
    const prices = await run("prices", "2026-12-21T12:00:00Z");
    const closing = await run("closing", "2026-12-21T12:00:00Z");
    await db.insert(factorySystems).values([
      system(old, { id: "old" }),
      system(prices, {}),
      system(prices, { id: "a2", family: "movement", market: "totals", estimate: 0.01 }),
      system(closing, {
        id: "c1",
        family: "situation",
        source: "standard",
        hours: null,
        conditions: ["night game"],
        estimate: -0.03,
      }),
    ]);
  });

  it("returns each slate's latest run, prices first", async () => {
    const runs = await latestFactoryRuns(db);
    expect(runs.map((r) => [r.slate, r.ranAt])).toEqual([
      ["prices", "2026-12-21T12:00:00.000Z"],
      ["closing", "2026-12-21T12:00:00.000Z"],
    ]);
    expect(runs[0]!.info.systems).toBe(3);
  });

  it("lists only the latest runs' systems, best estimate first", async () => {
    const { rows, total } = await listFactorySystems(db);
    expect(rows.map((r) => r.id)).toEqual(["a2", "a1", "c1"]);
    expect(total).toBe(3);
    expect(rows[1]).toMatchObject({ slate: "prices", conditions: ["home", "underdog"], hours: 24 });
  });

  it("filters, searches every word and pages", async () => {
    const ids = async (f: Parameters<typeof listFactorySystems>[1]) =>
      (await listFactorySystems(db, f)).rows.map((r) => r.id);
    expect(await ids({ slate: "closing" })).toEqual(["c1"]);
    expect(await ids({ family: "movement", market: "totals" })).toEqual(["a2"]);
    expect(await ids({ q: "Underdog HOME", market: "spreads" })).toEqual(["a1"]);
    expect(await ids({ q: "100%" })).toEqual([]);
    expect(await ids({ stage: "validated" })).toEqual([]);
    const page = await listFactorySystems(db, { limit: 1, offset: 1 });
    expect([page.rows[0]!.id, page.total]).toEqual(["a1", 3]);
  });

  it("finds one system, or null", async () => {
    expect((await getFactorySystem(db, "c1"))?.hours).toBeNull();
    expect(await getFactorySystem(db, "nope")).toBeNull();
  });
});
