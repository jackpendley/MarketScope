import { describe, expect, it } from "vitest";
import { ledgerSentence, TRIALS } from "./trials-ledger";

describe("trials ledger", () => {
  it("adds up", () => {
    expect(TRIALS.run).toBeLessThanOrEqual(TRIALS.registered);
    expect(TRIALS.claim_ids).toHaveLength(TRIALS.claims);
    const split = [
      ...TRIALS.confirmed,
      ...TRIALS.not_confirmed,
      ...TRIALS.withdrawn,
      ...TRIALS.awaiting_confirmation,
    ];
    expect(split.sort()).toEqual([...TRIALS.claim_ids].sort());
    expect(TRIALS.expected_by_chance).toBeCloseTo(TRIALS.run * TRIALS.alpha_one_sided, 1);
  });

  it("puts every catalog's best result beside the best of as many zero-edge systems", () => {
    for (const b of TRIALS.best_of) {
      expect(b.null.p95).toBeGreaterThan(b.null.median);
      expect(b.best_z).toBeLessThan(b.null.p95); // none of today's catalogs beats luck
    }
  });

  it("summarizes the ledger in one sentence", () => {
    expect(ledgerSentence()).toMatch(/^\d+ pre-registered tests run .* \d+ met their claim rule/);
  });
});
