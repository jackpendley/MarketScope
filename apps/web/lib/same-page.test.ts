import { describe, expect, it } from "vitest";
import { staysOnPage } from "./same-page";

describe("staysOnPage", () => {
  it("is true when only the search params change", () => {
    expect(staysOnPage("/ratings?sort=adjPace", "/ratings")).toBe(true);
    expect(staysOnPage("/ratings", "/ratings")).toBe(true);
  });

  it("is false for another page, even one below this one", () => {
    expect(staysOnPage("/teams/KC?season=2026", "/teams/BUF")).toBe(false);
    expect(staysOnPage("/portfolio/benchmarks", "/portfolio")).toBe(false);
  });

  it("is false for a link to a section, which should scroll there", () => {
    expect(staysOnPage("/portfolio?page=2#systems", "/portfolio")).toBe(false);
    expect(staysOnPage("#main", "/portfolio")).toBe(false);
  });
});
