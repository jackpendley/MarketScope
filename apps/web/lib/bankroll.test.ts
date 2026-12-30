import { expect, it } from "vitest";
import { parseBankroll } from "./bankroll";

it("reads dollars however they are typed, and nothing as forgetting it", () => {
  for (const typed of ["10000", "$10,000", " 10 000 ", "10,000.99"])
    expect(parseBankroll(typed)).toEqual({ ok: true, dollars: 10_000 });
  expect(parseBankroll("")).toEqual({ ok: true, dollars: null });
  expect(parseBankroll(null)).toEqual({ ok: true, dollars: null });
});

it("refuses anything else", () => {
  for (const typed of ["0", "-5", "ten", "1e4", "0x10", "99999999", "0.5", "."])
    expect(parseBankroll(typed).ok).toBe(false);
});
