import { noVigChance, pinnacleMove, type BookLook, type Market } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import { firstSeen, moveRow, points } from "./pinnacle-move-view";

const T0 = Date.parse("2026-12-28T07:00:00Z");
const look = (
  hours: number,
  bookmakerKey: string,
  line: number | null,
  price1 = -110,
  price2 = -110,
): BookLook => ({
  bookmakerKey,
  observedAt: new Date(T0 + hours * 3_600_000).toISOString(),
  line,
  chance: noVigChance(price1, price2)!,
});
const BOOKS = ["draftkings", "fanduel", "betmgm", "hardrockbet"];
const GAME = { homeTeam: "Buffalo Bills", awayTeam: "Miami Dolphins", finished: false };
const row = (market: Market, looks: BookLook[], finished = false) =>
  moveRow(
    market,
    pinnacleMove(market, looks, [...BOOKS, "circa"])!,
    { ...GAME, finished },
    BOOKS,
    "America/Phoenix",
  );

describe("moveRow", () => {
  it("shows the move as the side it went toward sees it, in the reader's time zone", () => {
    const r = row("spreads", [
      look(0, "pinnacle", -3.5),
      look(6, "pinnacle", -3),
      ...[0, 6].map((h) => look(h, "draftkings", h ? -3 : -3.5)),
      ...[0, 6].map((h) => look(h, "fanduel", -3.5)),
      ...[0, 6].map((h) => look(h, "betmgm", h ? -4 : -3.5)),
    ]);
    expect(r).toMatchObject({
      label: "Spread",
      line: "+3.5 → +3",
      toward: "Dolphins",
      when: ["after Dec 28, 12:00 AM MST", "by Dec 28, 6:00 AM MST"],
      held: "Yes",
      heldNote: "At all 2 looks",
      followed: "1 of 3 followed",
      circa: null,
    });
    expect(r.rest).toEqual([
      "Haven't followed: FanDuel",
      "Moved the other way: BetMGM",
      "No price at the last look: Hard Rock",
    ]);
  });

  it("uses chances for a moneyline and says when only the price moved", () => {
    const m = [look(0, "pinnacle", null), look(0.1, "pinnacle", null, -120, 100)];
    const r = row("h2h", m);
    expect(r.line).toBe("50.0% → 52.3%");
    expect(r.size).toBe("+2.3 points");
    expect(r.when).toEqual(["about Dec 28, 12:06 AM MST"]);
    expect(r.followed).toBe("None to compare");
    const total = row("totals", [look(0, "pinnacle", 44.5), look(6, "pinnacle", 44.5, 100, -120)]);
    expect(total).toMatchObject({ line: "44.5, price only", toward: "Under" });
  });

  it("says when the side switched, and when nothing is left of a move", () => {
    const flipped = row("totals", [
      look(0, "pinnacle", 44.5),
      look(6, "pinnacle", 43.5),
      look(12, "pinnacle", 45.5),
    ]);
    expect(flipped).toMatchObject({
      toward: "Over",
      held: "Switched sides",
      heldSince: "Dec 28, 12:00 PM MST",
    });
    const back = row("spreads", [
      look(0, "pinnacle", -3),
      look(6, "pinnacle", -4),
      look(12, "pinnacle", -3),
      look(0, "draftkings", -3),
      look(12, "draftkings", -4),
    ]);
    expect(back).toMatchObject({ toward: null, size: null, held: "No move left", followed: "–" });
    expect(back.line).toBe("Bills −3");
    expect([back.step, back.when]).toEqual([null, []]);
  });

  it("shows Circa only for a finished game", () => {
    const looks = [
      look(0, "pinnacle", -3),
      look(6, "pinnacle", -3.5),
      look(0, "circa", -3),
      look(6, "circa", -3.5),
    ];
    expect(row("spreads", looks).circa).toBeNull();
    const after = row("spreads", looks, true);
    expect(after.circa).toBe("moved the same way");
    expect(after.when).toEqual(["at Dec 28, 6:00 AM MST"]); // known to the minute
    expect(after.heldNote).toBe("Never the other side");
    expect(after.followed).toBe("None to compare"); // Circa isn't counted among them
    expect(row("spreads", looks.slice(0, 2), true).circa).toBe("no price");
  });

  it("gives one first look, or each market's own when they differ", () => {
    const at = (market: Market, hours: number) => {
      const line = market === "h2h" ? null : 44.5;
      const looks = [look(hours, "pinnacle", line), look(9, "pinnacle", line, 100, -120)];
      return { market, move: pinnacleMove(market, looks, [])! };
    };
    const seen = (...hours: number[]) =>
      firstSeen([at("spreads", hours[0]!), at("h2h", hours[1]!)], "America/Phoenix");
    expect(seen(0, 0)).toBe("Dec 28, 12:00 AM MST");
    expect(seen(0, 6)).toBe("Dec 28, 12:00 AM MST (spread), Dec 28, 6:00 AM MST (moneyline)");
  });

  it("never signs a change that prints as zero", () => {
    expect([points(0.0004), points(-0.0004), points(0.021), points(-0.021)]).toEqual([
      "0.0",
      "0.0",
      "+2.1",
      "−2.1",
    ]);
  });
});
