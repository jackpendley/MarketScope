import { describe, expect, it } from "vitest";
import {
  DEFAULT_TEASER_PRICE,
  legBreakEven,
  parseTeaserPrice,
  TEASER_BOOKS,
  ticketRecord,
  ticketResult,
  ticketUnits,
} from "./teasers";
import type { PaperTeaserRow } from "@marketscope/db";

const legs = (a: string | null, b: string | null) => [{ result: a }, { result: b }];
const ticket = (a: string | null, b: string | null) =>
  ({ legs: legs(a, b) }) as unknown as PaperTeaserRow;

describe("teaser tickets", () => {
  it("wins only when both legs win, and settles on the first loss", () => {
    expect(ticketResult(legs("win", "win"))).toBe("win");
    expect(ticketResult(legs("win", "loss"))).toBe("loss");
    expect(ticketResult(legs("loss", null))).toBe("loss");
    expect(ticketResult(legs("win", null))).toBeNull();
  });

  it("returns the stake on a push, unless the other leg lost", () => {
    expect(ticketResult(legs("win", "push"))).toBe("push");
    expect(ticketResult(legs("push", "loss"))).toBe("loss");
    expect(ticketUnits("push", -135)).toBe(0);
  });

  it("pays one bet per ticket at the chosen price, not one per leg", () => {
    const r = ticketRecord(
      [ticket("win", "win"), ticket("win", "loss"), ticket("push", "win"), ticket(null, "win")],
      -125,
    );
    expect(r).toEqual({ won: 1, lost: 1, refunded: 1, open: 1, units: 0.8 - 1 });
  });

  it("knows the leg win rate each price needs", () => {
    expect(legBreakEven(-120)).toBeCloseTo(0.7385, 4);
    expect(legBreakEven(-125)).toBeCloseTo(0.7454, 4);
    expect(legBreakEven(-135)).toBeCloseTo(0.7579, 4);
  });

  it("falls back to the default price", () => {
    expect(parseTeaserPrice("-120")).toBe(-120);
    expect(parseTeaserPrice("100")).toBe(DEFAULT_TEASER_PRICE);
    expect(parseTeaserPrice(undefined)).toBe(DEFAULT_TEASER_PRICE);
  });

  it("lists books best price first, with the ones that price by legs last", () => {
    const prices = TEASER_BOOKS.map((b) => b.price ?? -Infinity);
    expect(prices).toEqual([...prices].sort((a, b) => b - a));
  });
});
