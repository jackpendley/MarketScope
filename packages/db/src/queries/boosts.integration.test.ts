import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { authUsers, boostPriceChecks } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import {
  boostUsage,
  claimBoostCheck,
  correctUserBoost,
  deleteUserBoost,
  finishBoostCheck,
  latestBoostPrices,
  listUserBoosts,
  saveUserBoosts,
} from "./boosts";

const { db, sql, close } = openTestDb();
afterAll(() => close());

const boost = (matchKey: string, percent = 25) => ({
  matchKey,
  asRead: { percent },
  terms: { percent },
});
const caps = { monthlyCredits: 100, monthlyReads: 2 };

beforeEach(async () => {
  await resetDatabase(sql);
  await db
    .insert(authUsers)
    .values(
      ["a", "b"].map((id) => ({ id, name: id, email: `${id}@example.test`, emailVerified: true })),
    );
});

describe("saved boosts", () => {
  it("keeps each account's boosts to itself", async () => {
    await saveUserBoosts(db, "a", [boost("one")]);
    await saveUserBoosts(db, "b", [boost("one", 50)]);
    const [mine] = await listUserBoosts(db, "a");
    expect(mine).toMatchObject(boost("one"));
    await correctUserBoost(db, "b", mine!.id, { percent: 99 });
    await deleteUserBoost(db, "b", mine!.id);
    expect(await listUserBoosts(db, "a")).toEqual([mine]);
    await deleteUserBoost(db, "a", mine!.id);
    expect(await listUserBoosts(db, "a")).toEqual([]);
    expect(await listUserBoosts(db, "b")).toHaveLength(1);
  });

  it("updates a boost that is saved again, and keeps the reading when one is corrected", async () => {
    await saveUserBoosts(db, "a", [boost("one"), boost("two")]);
    await saveUserBoosts(db, "a", [boost("one", 30)]);
    const rows = await listUserBoosts(db, "a");
    expect(rows.map((r) => r.terms)).toEqual([{ percent: 30 }, { percent: 25 }]);
    await correctUserBoost(db, "a", rows[0]!.id, { percent: 35 });
    expect((await listUserBoosts(db, "a"))[0]).toMatchObject({
      asRead: { percent: 30 },
      terms: { percent: 35 },
    });
  });
});

describe("what the page may spend", () => {
  it("books the full price first and refuses past the month's cap", async () => {
    const claim = { kind: "prices" as const, credits: 60, ...caps };
    const id = await claimBoostCheck(db, "a", claim);
    expect(await claimBoostCheck(db, "b", claim)).toBeNull(); // one key for every account
    await finishBoostCheck(db, "a", id!, { outcome: "ok", creditsUsed: 19 });
    expect(await boostUsage(db)).toEqual({ credits: 19, reads: 0 });
    expect(await claimBoostCheck(db, "a", claim)).not.toBeNull();
  });

  it("counts two requests made at once", async () => {
    const claims = await Promise.all(
      [1, 2].map(() => claimBoostCheck(db, "a", { kind: "prices", credits: 60, ...caps })),
    );
    expect(claims.filter((c) => c !== null)).toHaveLength(1);
  });

  it("counts screenshots by number and starts over each month", async () => {
    const claim = { kind: "screenshot" as const, credits: 0, ...caps };
    for (let i = 0; i < 2; i++) expect(await claimBoostCheck(db, "a", claim)).not.toBeNull();
    expect(await claimBoostCheck(db, "a", claim)).toBeNull();
    await db.update(boostPriceChecks).set({ startedAt: "2026-01-31T23:59:00Z" });
    expect(await boostUsage(db)).toEqual({ credits: 0, reads: 0 });
  });

  it("keeps only an account's newest prices", async () => {
    const check = async (user: string, prices: unknown[]) => {
      const id = await claimBoostCheck(db, user, {
        kind: "prices",
        credits: 1,
        ...caps,
      });
      await finishBoostCheck(db, user, id!, { outcome: "ok", creditsUsed: 1, prices });
    };
    expect(await latestBoostPrices(db, "a")).toBeNull();
    await check("b", [{ price: 1 }]);
    await check("a", [{ price: 2 }]);
    await check("a", [{ price: 3 }]);
    expect((await latestBoostPrices(db, "a"))!.prices).toEqual([{ price: 3 }]);
    expect((await latestBoostPrices(db, "b"))!.prices).toEqual([{ price: 1 }]);
    const kept = await db.select({ prices: boostPriceChecks.prices }).from(boostPriceChecks);
    expect(kept.filter((r) => r.prices !== null)).toHaveLength(2);
  });
});
