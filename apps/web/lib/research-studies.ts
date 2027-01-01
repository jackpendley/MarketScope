// The pre-registered football studies (MS-035, ADR-043), summarized from the committed reports in
// research/reports/. The study code, not this page, is the source of truth. Cards whose runners record
// results (ADR-072) read their numbers from generated/study-results.json; the rest are still copied
// from the committed reports by hand.

import family from "./generated/confirmation-family.json";
import results from "./generated/study-results.json";

export const REPO = "https://github.com/jackpendley/MarketScope/blob/main";
export const PREREGISTRATION = `${REPO}/research/PREREGISTRATION.md`;

/** "discovery claim": met on the discovery sample, not yet confirmed on the held-out weeks. */
export type StudyStatus =
  "claim" | "discovery claim" | "no claim" | "inconclusive" | "waiting for data";

/** One registered primary scored on the held-out weeks (Addendum V), from the runner's own output. */
export type Confirmation = {
  /** Key in generated/study-results.json, e.g. "S2b-confirmation". */
  key: string;
  label: string;
  estimate: string;
  interval: string;
  /** The registered rule's verdict on the held-out weeks, in words. */
  verdict: string;
  /** Whether a registered claim survives Holm across the confirmation family; null when nothing was claimed. */
  holm: boolean | null;
  /** The report that computed it (S2c, for example, comes from the market-ML runner). */
  report: string | null;
};

export type Study = {
  id: string;
  title: string;
  question: string;
  window: string;
  status: StudyStatus;
  /** The primary estimate with its 95% interval, as reported. Null until the study has run. */
  primary: { label: string; estimate: string; interval: string; threshold?: number } | null;
  finding: string;
  /** A known weakness found after the result, shown above the finding until it is settled. */
  caveat?: string;
  /** A later registered retest on other data. `overturned`: it takes back what the held-out weeks confirmed. */
  retest?: { label: string; result: string; report: string; overturned: boolean };
  /** Exploratory results: labeled as such on the page. */
  exploratory: string[];
  report: string | null;
  /** Weeks 7–14 (Addendum V): the registered primaries re-scored once on held-out games. */
  confirmations?: Confirmation[];
  confirmationReport?: string;
  /** The sample behind the primary, for the power line (MS-070). Cards with runner-recorded results
   * fall back to the runner's games or positions. */
  sample?: { n: number; unit: string };
};

type GeneratedResult = {
  value: number;
  low: number;
  high: number;
  digits: number;
  positions: number | null;
  games: number | null;
  weeks: number | null;
  commit: string;
  dirty: boolean;
  dataset: string | null;
  report: string | null;
};

/** Results written by the research runners (`research/.../results.py`, ADR-072). */
export const GENERATED_RESULTS = results as Record<string, GeneratedResult>;

const signed = (x: number, digits: number) => `${x < 0 ? "−" : "+"}${Math.abs(x).toFixed(digits)}`;

/** A card's primary estimate and interval, taken from the runner's output instead of copied by hand. */
export function generatedPrimary(id: string, label: string): NonNullable<Study["primary"]> {
  const r = GENERATED_RESULTS[id];
  if (!r) throw new Error(`No generated result for study ${id}`);
  return {
    label,
    estimate: signed(r.value, r.digits),
    interval: `${signed(r.low, r.digits)} to ${signed(r.high, r.digits)}`,
  };
}

type FamilyEntry = { claimed?: boolean; holm?: boolean; p?: number; pending?: boolean };
/** Registered verdicts and the Holm sensitivity (research/.../run_confirmation_summary.py). */
export const CONFIRMATION_FAMILY = family as Record<string, FamilyEntry>;

/** A confirmation result read from the runner's output; `familyKey` names its Addendum V primary. */
export function confirmed(
  key: string,
  familyKey: string,
  label: string,
  verdict: string,
  unsigned = false,
): Confirmation {
  const r = GENERATED_RESULTS[key];
  const f = CONFIRMATION_FAMILY[familyKey];
  if (!r) throw new Error(`No generated result for ${key}`);
  if (!f || f.pending) throw new Error(`No confirmation-family entry for ${familyKey}`);
  return {
    key,
    label,
    estimate: unsigned ? r.value.toFixed(r.digits) : signed(r.value, r.digits),
    interval: unsigned
      ? `${r.low.toFixed(r.digits)} to ${r.high.toFixed(r.digits)}`
      : `${signed(r.low, r.digits)} to ${signed(r.high, r.digits)}`,
    verdict,
    holm: f.claimed ? Boolean(f.holm) : null,
    report: r.report ? `${REPO}/research/${r.report}` : null,
  };
}

export const STUDIES: Study[] = [
  {
    id: "R1",
    title: "Market accuracy over time",
    question: "Is the market consensus more accurate at kickoff than six days out?",
    window: "2026 regular season, 77 games",
    status: "no claim",
    sample: { n: 77, unit: "games" },
    primary: {
      label: "Error 6 days out minus error at the close (points)",
      estimate: "+0.03",
      interval: "−0.26 to +0.28",
    },
    finding:
      "The consensus six days before kickoff was as accurate as the closing consensus on these games. No sportsbook's closing line was more accurate than the consensus.",
    exploratory: [],
    report: `${REPO}/research/reports/football-studies-v1.md`,
  },
  {
    id: "R2",
    title: "Injury news",
    question:
      "How far does the consensus move after a starter is newly listed Out, and is a QB different?",
    window: "2026 live injury snapshots",
    status: "waiting for data",
    primary: null,
    finding:
      "Needs at least 30 qualifying injury events from the daily injury snapshots, which began on 2026-10-18. R2h and R2w answer the question with historical data in the meantime.",
    exploratory: [],
    report: null,
  },
  {
    id: "R2h",
    title: "Are injuries priced? (history)",
    question:
      "Does the injury part of the model's estimate, from final injury reports, predict results against the closing line?",
    window: "2016–24 regular seasons, 2,367 games",
    status: "no claim",
    sample: { n: 2367, unit: "games" },
    primary: {
      label: "Result vs the close, per point of the model's injury adjustment",
      estimate: "+0.11",
      interval: "−0.27 to +0.50",
    },
    finding:
      "Not distinguishable from zero: by kickoff the closing line already carries what the final injury report says, as valued by the model.",
    exploratory: [
      "Neither the QB part (−0.16) nor the non-QB part (+0.41) is distinguishable from zero on its own.",
    ],
    report: `${REPO}/research/reports/r2h-injuries-priced.md`,
  },
  {
    id: "R2w",
    title: "Injury news during the week",
    question:
      "Does the consensus move between six days out and kickoff when a starter who played last week is ruled Out?",
    window: "2026 weeks 1–6, 77 games, 80 events",
    status: "claim",
    sample: { n: 77, unit: "games" },
    primary: {
      label: "Line move toward the opponent, per newly-out starter (points)",
      estimate: "+0.40",
      interval: "+0.14 to +0.73",
    },
    finding:
      "Yes: the consensus moved about 0.4 points toward the opponent for each starter newly ruled Out. With R2h, the picture is that the market absorbs absences during the week and has priced them by kickoff.",
    exploratory: [
      "Counting non-QB starters only, a check added after seeing the result: +0.30 (+0.12 to +0.51).",
      "Only 5 QB events, short of the 10 a QB claim needs.",
    ],
    report: `${REPO}/research/reports/r2w-injury-moves.md`,
  },
  {
    id: "R3",
    title: "Wind and totals",
    question: "Is forecast wind under- or over-priced in closing totals?",
    window: "2024–26, 534 outdoor games",
    status: "inconclusive",
    sample: { n: 534, unit: "games" },
    primary: {
      label: "Actual minus closing total, per mph of forecast wind",
      estimate: "−0.08",
      interval: "−0.38 to +0.20",
    },
    finding:
      "The gate needs 30 games with forecast wind of at least 15 mph; there are 29. The study is re-run once the gate is met.",
    exploratory: [
      "The market lowers closing totals by about 0.19 points per mph of forecast wind.",
    ],
    report: `${REPO}/research/reports/football-studies-v1.md`,
  },
  {
    id: "R4",
    title: "Is performance priced?",
    question:
      "When MarketScope Ratings disagree with the closing line, does the result lean toward the ratings?",
    window: "2016–24 regular seasons",
    status: "no claim",
    sample: { n: 2367, unit: "games" },
    primary: {
      label: "Result vs the close, per point of rating gap",
      estimate: "+0.12",
      interval: "−0.05 to +0.29",
    },
    finding:
      "Not distinguishable from zero, and negative (−0.11) on 2023–24, the seasons the ratings were not fitted on. The closing line already prices what the ratings measure.",
    exploratory: [
      "In 2026 the consensus moved toward the ratings between six days out and kickoff (+0.10 per point of gap, 0.03 to 0.18). This may reflect shared news rather than the ratings leading the market.",
    ],
    report: `${REPO}/research/reports/football-studies-v1.md`,
  },
  {
    id: "R5",
    title: "Luck",
    question: "Does the market overrate teams that have won more than their play deserved?",
    window: "2016–24, from week 5",
    status: "no claim",
    sample: { n: 1796, unit: "games" },
    primary: {
      label: "Result vs the close, per win of luck difference",
      estimate: "−0.02",
      interval: "−0.50 to +0.47",
    },
    finding: "No sign that the closing line overrates lucky teams.",
    exploratory: [
      "Luck does not persist: luck through week 9 does not predict luck over the rest of the season.",
    ],
    report: `${REPO}/research/reports/football-studies-v1.md`,
  },
  {
    id: "R6",
    title: "Model + market blend",
    question:
      "Does blending the model's win probability with the closing market beat the market alone?",
    window: "2023–24, 570 games (walk-forward)",
    status: "no claim",
    sample: { n: 570, unit: "games" },
    primary: {
      label: "Blend Brier minus close Brier",
      estimate: "+0.0026",
      interval: "+0.0006 to +0.0047",
    },
    finding:
      "The blend was slightly less accurate than the close, so the published nfelo result does not replicate for this model. The weight rule, fitted each week on the previous four, mostly chose a weight of 0, meaning the market alone.",
    exploratory: [
      "A fixed 35% model weight (nfelo's setting) was also worse than the close: +0.0027 (+0.0005 to +0.0047).",
    ],
    report: `${REPO}/research/reports/r6-model-market-blend.md`,
  },
  {
    id: "R7",
    title: "Play-caller continuity",
    question:
      "Does an offense keep more of its level into next season when its play-caller stays, holding the QB fixed?",
    window: "2016–24, 256 team-season pairs",
    status: "no claim",
    sample: { n: 256, unit: "team-season pairs" },
    primary: {
      label: "Extra carryover with the same play-caller",
      estimate: "+0.02",
      interval: "−0.23 to +0.25",
    },
    finding:
      "Once QB continuity is accounted for, keeping the play-caller adds no measurable carryover. Keeping the main QB does (+0.33, 0.04 to 0.60). Re-run after the MS-035c coaching corrections: unchanged.",
    exploratory: [
      "Defense: no continuity effect for the defensive play-caller (+0.01, −0.24 to +0.27).",
      "Scheme: across 20 play-callers who moved teams, neither pass rate over expected nor pace clearly followed them.",
    ],
    report: `${REPO}/research/reports/r7-play-caller.md`,
  },
];

// The sharp-market studies (MS-043, PREREGISTRATION.md Addenda C and D), from
// research/reports/sharp-market-discovery.md. Discovery = 2026 weeks 1–6; the same code re-runs on
// weeks 7–14 before any result counts as established.
export const MARKET_STUDIES: Study[] = [
  {
    id: "S1",
    title: "Who moves first?",
    question:
      "When Pinnacle and a US retail book make the same spread change within an hour, which one changes first?",
    window: "2026 weeks 1–6, 91 games, 216 matched Pinnacle–retail changes",
    status: "no claim",
    sample: { n: 91, unit: "games" },
    primary: {
      label: "Share of matched changes where Pinnacle moved first (claim if above 0.5)",
      estimate: "0.741",
      interval: "0.680 to 0.798",
      threshold: 0.5,
    },
    finding:
      "On the free feed, Pinnacle changed its number first about three times in four. Circa led about as often (0.735). Retail books seldom followed quickly: 4–15% of Pinnacle's changes were matched within an hour, and 43–83% never before kickoff.",
    retest: {
      label: "Paid prices, 2020–24 (Addendum BA)",
      result:
        "Not confirmed. Among 1,579 matched changes in 1,343 games, Pinnacle was first in 26.9% (97.5% CI 24.1 to 30.1). The two feeds name Pinnacle's main line differently: one uses the line closest to even, the other keeps a line and lets its price move. The answer flips with that choice, so neither result shows who leads.",
      report: `${REPO}/research/reports/late-feed.md`,
      overturned: true,
    },
    exploratory: [
      "Pinnacle led more often more than 48 hours before kickoff (83%) than in the final 6 hours (63%).",
      "Bookmaker.eu led retail in 0.637 of its matched changes (0.525 to 0.744).",
    ],
    report: `${REPO}/research/reports/sharp-market-discovery.md`,
    confirmations: [
      confirmed(
        "S1-confirmation",
        "MS-043 S1",
        "Share where Pinnacle moved first (claim if above 0.5)",
        "Held again on the same feed, then withdrawn after the retest.",
        true,
      ),
    ],
    confirmationReport: `${REPO}/research/reports/sharp-market-confirmation.md`,
  },
  {
    id: "S2",
    title: "Stale retail numbers",
    question:
      "A minute after Pinnacle moves, a retail book still shows the old number on the side Pinnacle moved toward. Does taking it beat Pinnacle's close?",
    window: "2026 weeks 1–6, 1,450 cases in 89 games",
    status: "claim",
    sample: { n: 89, unit: "games" },
    primary: {
      label: "Mean closing-line value (points)",
      estimate: "+0.44",
      interval: "+0.36 to +0.52",
    },
    finding:
      "Confirmed in points, and only in points. The old number starts half a point ahead of Pinnacle's new one, so its closing-line value in points is positive by construction; counted at the price the book charged, it is worth about nothing (S2c). The books keep the old number up and charge for it.",
    retest: {
      label: "Paid prices, 2020–24 (Addendum BA)",
      result:
        "Still true in points only. An old number at −110 or better, one snapshot after Pinnacle moved, was worth +0.50 points, all of it the +0.62 head start it begins with. At its price it was worth −2.0% per unit (97.5% CI −2.6 to −1.3; 1,115 cases). Retail books still showed the old number at the next snapshot 66% of the time.",
      report: `${REPO}/research/reports/late-feed.md`,
      overturned: false,
    },
    exploratory: [
      "Hypothetical cover rate 53.7% against a 52.9% break-even at the posted prices: not distinguishable from break-even over one season.",
      "Counting the price (MS-046): −2.0% per unit against Pinnacle's no-vig close (−2.7% to −1.3%). The books keep the old number but charge for it, so the points overstate it.",
      "At standard prices (−110 or better): −0.6% (−1.5% to +0.3%), close to break-even. Found after the fact, so it is pre-registered (Addenda D and H) for the held-out weeks.",
      "Totals, same rule: +0.55 points (+0.43 to +0.68).",
    ],
    report: `${REPO}/research/reports/sharp-market-discovery.md`,
    confirmations: [
      confirmed(
        "S2-confirmation",
        "MS-043 S2",
        "Mean closing-line value (points)",
        "Confirmed in points.",
      ),
      confirmed(
        "S2b-confirmation",
        "MS-043 S2b",
        "At −110 or better, mean closing-line value (points; Addendum D)",
        "Confirmed in points.",
      ),
      confirmed(
        "S2c-confirmation",
        "MS-043 S2c",
        "At −110 or better, price-aware value per unit (Addendum H)",
        "No claim: at their price the old numbers are not worth taking.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/sharp-market-confirmation.md`,
  },
  {
    id: "S3",
    title: "Steam",
    question:
      "When three of seven books move the spread the same way within ten minutes, does Pinnacle keep moving that way until kickoff?",
    window: "2026 weeks 1–6, 120 episodes",
    status: "claim",
    sample: { n: 120, unit: "episodes" },
    primary: {
      label: "Pinnacle's further move to the close, in the steam direction (points)",
      estimate: "+0.17",
      interval: "+0.01 to +0.34",
    },
    finding:
      "A little, and only just: the interval barely clears zero. A reference book was among the first three movers in 92% of episodes.",
    caveat:
      "Four of the seven books' prices came from a free feed later found to be often late: it matched 82% of DraftKings' quotes and 93% of FanDuel's in our own snapshots. Which episodes count, and when they start, depend on that timing. They also depend on which line each feed calls the main one, which reversed S1. How much this changes the result isn't known, and no retest is registered.",
    exploratory: [
      "Retail books that had not yet moved were +0.82 points (+0.56 to +1.07) better than Pinnacle's close, at −125 or better.",
      "Totals: +0.24 points (+0.12 to +0.37).",
      "Limits and key numbers (S4, S5): Pinnacle changes at higher limits reversed more often (45% vs 37%); key-number changes reversed less (33% vs 41%). Descriptive only.",
    ],
    report: `${REPO}/research/reports/sharp-market-discovery.md`,
    confirmations: [
      confirmed(
        "S3-confirmation",
        "MS-043 S3",
        "Pinnacle's further move to the close (points)",
        "Confirmed: steam kept going.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/sharp-market-confirmation.md`,
  },
  {
    id: "M1",
    title: "Machine learning: Pinnacle's next move",
    question:
      "From the market's state 48, 24, 6 or 1 hours before kickoff, can a model predict which way Pinnacle's line goes by the close?",
    window:
      "2026 weeks 3–6, walk-forward (each week predicted from earlier weeks), 244 game-horizons",
    status: "no claim",
    sample: { n: 244, unit: "game-horizons" },
    primary: {
      label: "Log loss, model minus class-frequency baseline (negative = better)",
      estimate: "+0.417",
      interval: "+0.153 to +0.697",
    },
    finding:
      "No. The model did worse than simply predicting how often lines move at each horizon: with a few dozen games per week it fitted noise. Pinnacle's own direction looks unpredictable from this data, which is what an efficient sharp market would show.",
    exploratory: [
      "Pinnacle's line did not change at all from the decision time to the close in 52% of cases.",
    ],
    report: `${REPO}/research/reports/market-ml-discovery.md`,
    confirmations: [
      confirmed(
        "M1-confirmation",
        "MS-046 G1",
        "Log loss, model minus baseline (negative = better)",
        "The opposite: the model was worse than the baseline again.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/market-ml-confirmation.md`,
  },
  {
    id: "M2",
    title: "Machine learning: retail numbers worth taking",
    question:
      "Can a model find retail numbers whose price beats Pinnacle's no-vig close, once the value of each half-point (3 and 7 above all) is counted?",
    window: "2026 weeks 3–6, walk-forward, 1,892 book-side-horizons",
    status: "no claim",
    sample: { n: 1892, unit: "book-side-horizons" },
    primary: {
      label: "Mean value per unit of the model's selections (Pinnacle's no-vig close)",
      estimate: "+0.000",
      interval: "−0.019 to +0.020",
    },
    finding:
      "The model found numbers worth about break-even, not more. Every retail number averaged −4.6% (the books' margin); a simple rule, a better number than Pinnacle's at −125 or better, averaged −2.0%. Selecting by model closed that gap but did not open a positive one.",
    exploratory: ["Value rose with the number's head start over Pinnacle and with a better price."],
    report: `${REPO}/research/reports/market-ml-discovery.md`,
    confirmations: [
      confirmed(
        "M2-confirmation",
        "MS-046 G2",
        "Value per unit of the model's selections",
        "No claim.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/market-ml-confirmation.md`,
  },
  {
    id: "I1",
    title: "Injury news: the official report",
    question:
      "When teams file game-status designations (by 4 pm ET, two days before most games), does Pinnacle move on starters newly ruled Out?",
    window: "2026 weeks 2–6, 76 games, 95 newly-out starters",
    status: "no claim",
    sample: { n: 76, unit: "games" },
    primary: {
      label: "Pinnacle's move inside the report window per net newly-out starter (points)",
      estimate: "+0.02",
      interval: "−0.00 to +0.05",
    },
    finding:
      "Barely. By the time the designation is filed, the market has already moved: about two-thirds of the injury-driven move happens by four days before kickoff, around the midweek practice reports, and the filing window itself holds almost none of it.",
    exploratory: [
      "The move toward the healthier side reached +0.24 points four days out and +0.36 at the close (29 games with net news; noisy).",
    ],
    report: `${REPO}/research/reports/injury-windows-discovery.md`,
    confirmations: [
      confirmed(
        "I1-confirmation",
        "MS-047 I1",
        "Move inside the report window per net newly-out starter (points)",
        "No claim.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/injury-windows-confirmation.md`,
  },
  {
    id: "I2",
    title: "Injury news: slow retail books?",
    question:
      "When Pinnacle moves on injury news inside the report window, are the retail numbers left behind worth taking at their price?",
    window: "2026 weeks 2–6, 18 cases (gate: 50)",
    status: "inconclusive",
    sample: { n: 18, unit: "cases" },
    primary: {
      label: "Mean price-aware value per unit of the lagging numbers",
      estimate: "−0.003",
      interval: "−0.029 to +0.025",
    },
    finding:
      "Too few cases to say: because Pinnacle rarely moves in the report window, only 18 qualified. The confirmation weeks add more.",
    exploratory: [
      "Those 18 numbers stayed up for a median of about 32 hours, against about 5 hours for other stale numbers.",
    ],
    report: `${REPO}/research/reports/injury-windows-discovery.md`,
    confirmations: [
      confirmed(
        "I2-confirmation",
        "MS-047 I2",
        "Price-aware value per unit of the lagging numbers",
        "Inconclusive: 33 cases in 11 games, against a gate of 50 cases.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/injury-windows-confirmation.md`,
  },
  {
    id: "O1",
    title: "Retail openers",
    question:
      "When a retail book first posts a game at a better number than Pinnacle's at that moment, is it worth taking at its price?",
    window: "2026 weeks 1–6, 21 openers (books mostly open at Pinnacle's number)",
    status: "no claim",
    sample: { n: 21, unit: "openers" },
    primary: {
      label: "Mean value per unit against Pinnacle's no-vig close",
      estimate: "−0.023",
      interval: "−0.063 to +0.018",
    },
    finding:
      "No. Retail books rarely open off Pinnacle's number, and the few that did were not worth taking at their price.",
    exploratory: [
      "Openers more than a week before kickoff: −5.7% (8 cases); 2–7 days out: −0.2% (13 cases).",
    ],
    report: `${REPO}/research/reports/openers-totals-discovery.md`,
    confirmations: [
      confirmed("O1-confirmation", "MS-050 J1", "Value per unit of retail openers", "No claim."),
    ],
    confirmationReport: `${REPO}/research/reports/openers-totals-confirmation.md`,
  },
  {
    id: "T1",
    title: "Stale totals",
    question:
      "A minute after Pinnacle moves a total, a retail book still shows the old one. Is it worth taking at its price?",
    window: "2026 weeks 1–6, 1,286 cases",
    status: "no claim",
    sample: { n: 1286, unit: "cases" },
    primary: {
      label: "Mean value per unit against Pinnacle's no-vig close",
      estimate: "−0.018",
      interval: "−0.025 to −0.011",
    },
    finding:
      "No, and the interval is below zero. In points the old total looks half a point better (+0.55), but the books charge for it, exactly as with spreads.",
    exploratory: [
      "At −110 or better: −1.0% (−1.8% to −0.1%). Retail totals better than Pinnacle's at fixed times before kickoff: −3.0%.",
    ],
    report: `${REPO}/research/reports/openers-totals-discovery.md`,
    confirmations: [
      confirmed(
        "T1-confirmation",
        "MS-050 J2",
        "Value per unit of stale totals",
        "The opposite: below zero again.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/openers-totals-confirmation.md`,
  },
  {
    id: "X1",
    title: "Stale exchange prices",
    question:
      "On Novig, ProphetX and Kalshi, where other traders set the price and margins are thin, is an old line left up after Pinnacle moves worth taking after fees?",
    window: "2026 weeks 1–6, 1,715 cases with at least 100 available",
    status: "no claim",
    sample: { n: 1715, unit: "cases" },
    primary: {
      label: "Mean value per unit after fees (Pinnacle's no-vig close)",
      estimate: "−0.012",
      interval: "−0.016 to −0.008",
    },
    finding:
      "No, and the interval is below zero: exchange traders also price the lag in, and fees take the rest. Novig, which charges no fee, came closest at +0.4% (−0.2% to +0.9%), but only on thin quotes; with at least 1,000 available it was −0.1%. Its own test is pre-registered for the held-out weeks.",
    exploratory: [
      "Kalshi −2.6%, ProphetX −1.4% (its old line lasted a median of 32 minutes, against about five hours elsewhere).",
      "Exchange prices better than Pinnacle's at fixed times before kickoff: −3.0%.",
    ],
    report: `${REPO}/research/reports/exchanges-discovery.md`,
    confirmations: [
      confirmed(
        "X1-confirmation",
        "MS-051 K1",
        "Value per unit after fees, all exchanges",
        "The opposite: below zero again.",
      ),
      confirmed(
        "X1n-confirmation",
        "MS-051 K1n",
        "Novig only (Addendum L)",
        "No claim: break-even.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/exchanges-confirmation.md`,
  },
  {
    id: "M3",
    title: "Does the market move toward our model?",
    question:
      "Six days before kickoff, when MarketScope's ratings disagree with Pinnacle's line, does Pinnacle move toward the ratings by the close?",
    window: "2026 weeks 1–6, 66 games",
    status: "no claim",
    primary: generatedPrimary(
      "M3",
      "Pinnacle's move to the close per point of disagreement (points)",
    ),
    finding:
      "Not confirmed. On the held-out weeks the slope was about the same size as in discovery, an eighth of a point per point of disagreement, but its interval just reaches zero, so under the registered rule there is no claim. Taking the model's side early was worth −0.1% (−3.2% to +3.0%) against the close.",
    exploratory: [
      "No clear pattern by size of disagreement (9–15 positions per group).",
      "Is it the model or the early line? Both are measured from Pinnacle's line 6 days out, so noise in that line alone would give a positive slope. Shuffling model lines within weeks gives +0.020 (−0.006 to +0.046), far below +0.116. Against the market's own earlier closes, the model's coefficient is +0.100 (−0.008 to +0.238, 50 games): suggestive, not yet established (Addenda V and W).",
      "If weeks 7–14 confirm the slope, this is the case for buying earlier seasons of history to test it at scale.",
    ],
    report: `${REPO}/research/reports/model-open-discovery.md`,
    confirmations: [
      confirmed(
        "M3-confirmation",
        "MS-057 slope",
        "Pinnacle's move to the close per point of disagreement (points)",
        "Not confirmed: the interval just includes zero.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/model-open-confirmation.md`,
  },
  {
    id: "W2",
    title: "Model-priced teaser legs (Wong 2.0)",
    question:
      "If each six-point teaser leg is priced with the fair-value model instead of Wong's fixed ranges, do the selected legs clear the −125 break-even (74.5%)?",
    window: "2023–25 out of sample, 243 legs (model fitted on earlier seasons only)",
    status: "no claim",
    sample: { n: 243, unit: "legs" },
    primary: {
      label: "Win rate of model-selected legs (claim if above 0.745)",
      estimate: "0.745",
      interval: "0.687 to 0.798",
      threshold: 0.745,
    },
    finding:
      "Exactly at break-even. The model mostly re-selects Wong's legs, and it was slightly overconfident (it expected 76.7%). Tracked forward in the paper portfolio as Wong 2.0.",
    exploratory: [
      "Underdog legs (+1.5 to +3) won about 77–80% and favorite legs about 69–71%, as in the Wong backtest; seen twice in the same seasons, so only the 2026 forward record can test it.",
    ],
    report: `${REPO}/research/reports/teasers-model.md`,
  },
  {
    id: "C1",
    title: "Moneylines priced off the book's own spread",
    question:
      "When a retail book's moneyline is worth more than its own spread implies, is it worth more than the sharp books' closing moneyline?",
    window: "2026 weeks 1–6, 51 positions",
    status: "no claim",
    primary: generatedPrimary("C1", "Mean value per unit at the sharp-consensus close"),
    finding:
      "No, the opposite, in discovery and again on the held-out weeks. When a book's moneyline and spread disagreed, the sharp books sided with the moneyline's price, not the spread's: the spread was the number out of line. Every retail book was below zero.",
    exploratory: [],
    report: `${REPO}/research/reports/cross-market-discovery.md`,
    confirmations: [
      confirmed(
        "C1-confirmation",
        "MS-054 A",
        "Mean value per unit at the sharp-consensus close (dead markets removed)",
        "The opposite again: below zero.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/cross-market-confirmation.md`,
  },
  {
    id: "C2",
    title: "Retail prices above the sharp consensus",
    question:
      "When a retail book's spread, total or moneyline is worth more than the sharp-consensus fair price at the same line (Pinnacle, Circa, Bookmaker.eu, Novig), is it still worth more at the close?",
    window: "2026 weeks 1–6, 131 positions",
    status: "no claim",
    primary: generatedPrimary(
      "C2",
      "Mean value per unit at the sharp-consensus close (as registered)",
    ),
    finding:
      "Positive as registered, but checks after the run weakened it. The odds feed sometimes shows a dead sportsbook market as live: a Caesars −10 last updated on 1 September was still listed at kickoff on 18 October, when the real line was −7. The strongest positions sat on prices unchanged for days. With dead markets removed and prices scored against the sharp books' own numbers at the same line, the value was +2.2% (−0.1% to +4.3%). On the held-out weeks, counting only prices our own collector also saw, it did not hold: about break-even on the fair-value engine, and below zero against the sharp books' own prices. The claim needed both above zero.",
    exploratory: [
      "Hard Rock +3.1% (+0.6% to +5.1%) on 16 positions scored against the sharp books' own prices; seen after the run, so not evidence.",
      "Only 30 of 61 checkable positions on the held-out weeks were also seen by our collector, fewer than the 70% the pre-registration assumed.",
    ],
    report: `${REPO}/research/reports/cross-market-discovery.md`,
    confirmations: [
      confirmed(
        "C2-confirmation",
        "MS-054 B",
        "Corroborated positions, scored with the fair-value engine",
        "No claim: about break-even.",
      ),
      confirmed(
        "C2-confirmation-direct",
        "MS-054 B",
        "The same positions against the sharp books' own prices at that line",
        "No claim: below zero, though the interval is wide (16 positions).",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/cross-market-confirmation.md`,
  },
  {
    id: "A1",
    title: "Alternate lines above the sharp consensus",
    question:
      "Are retail alternate spreads and totals priced better than the sharp-consensus fair price at their exact line worth more at the close?",
    window: "2026 weeks 1–6, 6,278 alternates",
    status: "no claim",
    primary: generatedPrimary(
      "A1",
      "Mean value per unit at the sharp-consensus close (as registered)",
    ),
    finding:
      "Withdrawn: a measurement artifact. Our fair-value engine moves a sharp price to another line by adding the same probability shift at every line, which overstates the chances far from the main line, so the same model found the same value at the close. Scored against Pinnacle's, Circa's and Bookmaker.eu's own prices at the same alternate line, these candidates are worth −3.6% (−4.9% to −2.3%), and −5.1% beyond 3 points from the main line. The held-out weeks showed the same split.",
    exploratory: [
      "Within 1 point of the main line: +1.6% (+0.4% to +2.8%) against the sharp books' own prices, 115 alternates; registered for the held-out weeks only.",
      "With engine v3, whose line conversion is fitted to the sharp books' own alternate prices (post hoc): 3,049 candidates, +2.3% engine-scored and −1.1% (−2.7% to +0.6%) against the sharp books' own prices. The gap narrows from 7.9 to 3.4 points.",
      "Held-out weeks, within 1 point of the main line (registered secondary): −2.7% (−5.2% to +0.5%) against the sharp books' own prices.",
    ],
    report: `${REPO}/research/reports/alt-ladders-discovery.md`,
    confirmations: [
      confirmed(
        "A1-confirmation",
        "MS-055b alternates",
        "Mean value per unit, scored with the fair-value engine",
        "Positive again: the same engine artifact as in discovery.",
      ),
      confirmed(
        "A1-confirmation-direct",
        "MS-055b alternates",
        "Against the sharp books' own prices at the same alternate line",
        "No claim: below zero. The claim needed both above zero.",
      ),
    ],
    confirmationReport: `${REPO}/research/reports/alt-ladders-confirmation.md`,
  },
  {
    id: "F1",
    title: "Weather-forecast revisions and totals",
    question:
      "When a new weather-model run raises or lowers a game's wind forecast, do totals lag a forecast that is already public?",
    window: "2026 weeks 1–6, 77 outdoor games; 2 games with a qualifying revision, 15 positions",
    status: "no claim",
    primary: generatedPrimary(
      "F1",
      "Mean value per unit at the sharp-consensus close, forecast side taken 10 minutes after the run is public",
    ),
    finding:
      "Inconclusive despite the interval: only 2 games had a qualifying revision (early-season wind was calm), and a game bootstrap over 2 games cannot support a conclusion. The same positions 3 hours before the run existed were just as negative, so those lines moved for other reasons. Across all 908 model runs, Pinnacle's total did not visibly react to ECMWF wind revisions (+0.004 points per mph within 6 hours, −0.008 to +0.016). Confirmation covers weeks 7–18, where more wind is expected.",
    exploratory: [
      "Forecasts are archived ECMWF runs (Open-Meteo, CC BY 4.0), counted as public 6 hours after each run starts, rebuilt after the fact for every game.",
    ],
    report: `${REPO}/research/reports/weather-timing-discovery.md`,
  },
  {
    id: "Y1",
    title: "Favorite–longshot bias at the close",
    question:
      "Do NFL closing moneylines overprice longshots and underprice favorites, as the favorite–longshot bias would have it?",
    window:
      "Every final game with nflverse closing moneylines: discovery 2016–22 (1,895 games), confirmation 2023–26 (1,075)",
    status: "no claim",
    primary: {
      label:
        "Calibration slope of home wins on the logit of Shin's probability, 2016–22 (1 = calibrated; above 1 = the bias)",
      estimate: "1.030",
      interval: "0.947 to 1.118",
      threshold: 1,
    },
    finding:
      "No bias detected in either period. The slope was 1.030 in 2016–22 and 1.035 in 2023–26 (0.879 to 1.215, week-blocks): favorites priced at 75% won about 75.5% of the time. The study could only detect a slope change of about 0.18, so a small bias is not ruled out. Shin's and power's probabilities fit results slightly better than proportional devig in both periods, but within noise. The bands that looked mispriced in 2016–22 (60–70% favorites short by 5 points, 70–80% over by 4) reversed in 2023–26: noise, as four bands and no claim rule would suggest.",
    exploratory: [
      "At the closing price, every side priced 30% or less returned −16.6% in 2016–22 and −6.9% in 2023–26, against −6.6% and −9.8% if prices were fair. Sides priced 70% or more returned +1.7% and −4.5%. Hypothetical, at a price nobody could be sure to take.",
      "2026 venues (104 games all ten priced): slopes from 1.02 (Circa) to 1.11 (Pinnacle), each interval about ±0.5. Exchanges kept 0.5–1.0% of margin; the US retail books 4.1–4.3%.",
    ],
    report: `${REPO}/research/reports/favorite-longshot-discovery.md`,
    confirmationReport: `${REPO}/research/reports/favorite-longshot-confirmation.md`,
    sample: { n: 1895, unit: "games" },
  },
  {
    id: "Z",
    title: "Cross-book gaps, middles and best-price hold",
    question:
      "How often do NFL books leave prices that add to less than 100% across books, or middles where both sides can win, and how much margin is left once the best price is taken on each side?",
    window:
      "2026 weeks 1–15, 209 games; prices 48, 24, 6 and 1 hours before kickoff; descriptive, no claim rule (Addendum Z)",
    status: "no claim",
    primary: {
      label:
        "Mean value of every middle pair, % per unit, against the sharp books' own prices at both lines at the close",
      estimate: "−3.7",
      interval: "−3.8 to −3.5",
    },
    finding:
      "Middles are rare and lose. 814 pairs of retail lines left room for both sides to win; they landed 4.1% of the time against an 8.2% break-even, and were worth −3.7% per unit at the close. Pairs spanning a key number landed more often (5.4%) and still fell short. Shopping for the best price on each side is what helps: it cuts the margin from about 4.6–4.8% at one book to 1.9% on moneylines, 2.9% on spreads and 3.4% on totals, below Pinnacle's own 3.1%. Prices adding to less than 100% across two books appeared 18 times in 13 games, all moneylines and mostly involving Bookmaker; the only one our collector could check, it never saw.",
    exploratory: [
      "The frozen engine found positive value in 13 pairs in 5 games; none landed. Seven paired Caesars totals 2–3 points off the market, the dead-market pattern MS-054 found.",
      "A first smoke run counted 0.5-point gaps, where one side can at best push; they are not middles, and the full run excludes them.",
    ],
    report: `${REPO}/research/reports/middles-2026.md`,
    sample: { n: 814, unit: "middle pairs" },
  },
  {
    id: "AC-1",
    title: "Arizona prices better than the sharp books",
    question:
      "When the best price at twelve Arizona sportsbooks is worth at least 1% more than the fair price from Pinnacle, Circa and Bookmaker at the same exact line, is it still worth more at the close?",
    window: "2026 weeks 1–9, 136 games",
    status: "inconclusive",
    primary: generatedPrimary("AC-1", "Mean value per unit at the sharp books' close"),
    finding:
      "It met its registered rule, but no claim is made because the prices themselves are in doubt. Our own collector took a snapshot while the history feed showed the price for 6 of the 86 positions, and only 1 snapshot had the same line and price. For ordinary prices in the companion study it was 12 of 16. Errors in the feed can look like value at both ends, as in the earlier study of retail prices above the sharp consensus. The next test applies the same rule to prices we collect ourselves.",
    exploratory: [
      "Without Betfred, the most frequent book, the value was +2.4% (+1.4% to +3.4%); seen after the run.",
      "Totals alone were not distinguishable from zero: +0.7% (−0.6% to +1.9%).",
      "A published soccer rule for outlier prices found no qualifying NFL moneylines in 329 checks.",
    ],
    report: `${REPO}/research/reports/arizona-value-discovery.md`,
  },
  {
    id: "AC-2",
    title: "Following Pinnacle's moves at slower books",
    question:
      "After Pinnacle moves 1.5 points of probability toward one side within an hour, is the best Arizona price five minutes later worth more than it costs at the close?",
    window: "2026 weeks 1–9, 136 games",
    status: "no claim",
    primary: generatedPrimary("AC-2", "Mean value per unit at the sharp books' close"),
    finding:
      "No. By the time the move is visible, the price left at the other books costs about what the information is worth.",
    exploratory: [
      "The 71 positions already priced better than fair were worth +2.6% (+1.7% to +3.6%), which is the companion study's rule again, with the same doubt about the prices.",
    ],
    report: `${REPO}/research/reports/arizona-value-discovery.md`,
  },
  {
    id: "AE-1",
    title: "Player-prop prices better than the sharp books",
    question:
      "When a sportsbook's price on receptions or yardage is worth at least 2% more than the fair price from Pinnacle, Circa and Bookmaker at the same exact line, is it still worth more at the close?",
    window: "2026 weeks 1–9, 136 games",
    status: "inconclusive",
    primary: generatedPrimary("AE-1", "Mean value per unit at the sharp books' close"),
    finding:
      "It met its registered rule, but no claim is made because two other yardsticks don't agree. The other sportsbooks' closing prices valued the same positions at only +0.6% (+0.1% to +1.1%), and the actual results came to −4.7% per unit (−13.0% to +4.0%), an interval too wide to settle it. The prices come from a history feed that matched few of our own snapshots in the main-line study, and we have no prop snapshots to check it against.",
    exploratory: [
      "The sharp price had moved by the close for 374 of the 456 positions, so the result isn't a price that stood still.",
      "Three in four positions were receptions, and bet365 supplied a third of them.",
    ],
    report: `${REPO}/research/reports/props-discovery.md`,
  },
  {
    id: "AE-2",
    title: "Player-prop unders at the best price",
    question:
      "Is every under on receptions and yardage, at the best price an hour before kickoff, profitable on average?",
    window: "2026 weeks 1–9, 136 games",
    status: "no claim",
    primary: generatedPrimary("AE-2", "Profit per unit staked"),
    finding:
      "No. Unders at the best price roughly broke even. The test could only have detected an effect of about 4% or more. The overs beside them lost 8.0% per unit (3.8% to 12.2%), so the books' margin sits mostly on the over.",
    exploratory: [
      "Rushing-yard unders returned +7.4% (−0.3% to +14.7%). One of four stats looking good is what chance often produces, so it is not a finding.",
    ],
    report: `${REPO}/research/reports/props-discovery.md`,
  },
  {
    id: "AG-1",
    title: "Do prop prices move toward a player model?",
    question:
      "A machine-learning model projects receptions and yardage from football data only, trained on 2016–2025. When it disagrees with the market a day before kickoff, does the price move its way?",
    window: "2026 weeks 1–9, 136 games",
    status: "discovery claim",
    primary: generatedPrimary(
      "AG-1",
      "Change in the market's probability per unit of disagreement",
    ),
    finding:
      "Yes, but very little: the price closed about 2% of the gap by kickoff. Noise in the early price can create part of that by itself. Measured with different books on each side, the slope was +0.012 (+0.001 to +0.024). Weeks 10 onward will be tested once, after the season.",
    exploratory: [
      "The slope was about twice as large when absent teammates had at least 10% of the team's recent targets or carries: +0.037 (+0.007 to +0.071).",
    ],
    report: `${REPO}/research/reports/props-model-discovery.md`,
  },
  {
    id: "AG-2",
    title: "Does the player model know something the prop market doesn't?",
    question:
      "Given the market's price an hour before kickoff, does the model's disagreement help predict whether the player goes over the line?",
    window: "2026 weeks 1–9, 136 games",
    status: "discovery claim",
    primary: generatedPrimary(
      "AG-2",
      "Weight the model earns beside the market (0 = none, 1 = all)",
    ),
    finding:
      "Yes. About a quarter of its disagreement with the market was real information. The market by itself was still more accurate than the model by itself, so the model is useful only as an adjustment to the price. Weeks 10 onward will be tested once, after the season.",
    exploratory: [
      "Receptions (+0.41) and receiving yards (+0.30) carried the result; rushing yards showed nothing.",
      "Mixing model and market at that weight, positions worth at least 2% returned +7.2% per unit (−1.2% to +15.8%) over 558, nearly all unders. Three cutoffs were tried and zero is inside the interval, so this is a lead. The rule is registered for week 10 onward (AH-1).",
    ],
    report: `${REPO}/research/reports/props-model-discovery.md`,
  },
  {
    id: "AG-3",
    title: "Prop prices that look good to the player model",
    question:
      "When the model alone says a prop price is worth at least 5%, is it worth anything at the close?",
    window: "2026 weeks 1–9, 136 games",
    status: "no claim",
    primary: generatedPrimary("AG-3", "Mean value per unit at the close"),
    finding:
      "No. The model thought these prices were worth 19% on average; the closing market put them at −3.8%, which is the sportsbooks' margin. It overstates how much it knows.",
    exploratory: ["Actual results were +3.5% per unit (−2.1% to +9.2%), too wide to say anything."],
    report: `${REPO}/research/reports/props-model-discovery.md`,
  },
  {
    id: "AI-1",
    title: "Do our ratings beat the first totals the sportsbooks post?",
    question:
      "When DraftKings or FanDuel first posts a total and our ratings predict it will move by at least half a point, is that side worth anything at the close?",
    window: "2026 weeks 1–15, 224 games",
    status: "inconclusive",
    primary: {
      label: "Mean value at the close (% per unit)",
      estimate: "+0.49",
      interval: "−3.57 to +4.58",
    },
    finding:
      "Not shown. Older data suggested about +4%, but it had no posting times. With exact times, books post about 12 days out, before the previous week's games. The study fell two positions short of its minimum of 60, so it is inconclusive.",
    exploratory: [
      "57 of the 58 positions were unders. With the ratings shuffled among games, the same rule averaged −1.0%, well inside the uncertainty.",
    ],
    sample: { n: 58, unit: "positions" },
    report: `${REPO}/research/reports/early-totals.md`,
  },
  {
    id: "AI-2",
    title: "Do our ratings beat Tuesday's totals?",
    question:
      "Is the same position worth anything on Tuesday, once the ratings include the previous week's games?",
    window: "2026 weeks 1–15, 224 games",
    status: "inconclusive",
    primary: {
      label: "Mean value at the close (% per unit)",
      estimate: "−3.49",
      interval: "−5.43 to −1.51",
    },
    finding:
      "It looks like no. By Tuesday the positions were worth about what the sportsbook's margin alone would cost. The study is one position short of its minimum of 60, but the whole interval is below zero.",
    exploratory: ["They gained 0.2 points of line on average, far less than the margin costs."],
    sample: { n: 59, unit: "positions" },
    report: `${REPO}/research/reports/early-totals.md`,
  },
  {
    id: "AK-1",
    title: "Sportsbook prices better than Pinnacle's",
    question:
      "When a US sportsbook's price is at least 1% better than Pinnacle's fair price, and still there 15 minutes later, is it still worth more at the close?",
    window: "Built on 2020–22, checked once on 2023–24 (570 games)",
    status: "no claim",
    primary: {
      label: "Mean value at the close, 2023–24 (% per unit)",
      estimate: "−0.43",
      interval: "−0.82 to −0.05",
    },
    finding:
      "No. On 2020–22 these prices were worth +1.06% (+0.76% to +1.35%), so the rule went on to its one check, where the average was below zero in both seasons. An earlier look at 2026 had suggested about +3%, from a feed that was often late.",
    exploratory: [
      "Prices at least 3% better were worth +1.23% (+0.04% to +2.41%) on 2023–24, 203 of them. This was one of four cutoffs listed in advance as never claimed, so it is a lead and not a finding.",
      "Actual results were −1.6% per unit (−5.7% to +2.5%), too noisy to settle anything.",
    ],
    sample: { n: 1304, unit: "positions" },
    report: `${REPO}/research/reports/good-prices-check.md`,
  },
  {
    id: "AK-2",
    title: "A model that chooses the better prices",
    question:
      "Can machine learning tell which of those prices will hold their value, using only what was known at the time?",
    window: "Trained on earlier seasons, checked on 2023–24 (570 games)",
    status: "no claim",
    primary: {
      label: "Value of the prices it kept, against all of them (% per unit)",
      estimate: "+0.42",
      interval: "−0.43 to +1.27",
    },
    finding:
      "No. The prices it kept did slightly better, but by no more than chance could explain, and were worth about zero at the close. It also kept 24% of them, short of the third its rule required.",
    exploratory: [],
    sample: { n: 1304, unit: "positions" },
    report: `${REPO}/research/reports/good-prices-check.md`,
  },
  {
    id: "AL-1",
    title: "Player props: blending our model with the market",
    question:
      "When our player projections, given a small weight beside the market's price, say a prop is worth at least 2%, is it profitable?",
    window: "2023–24, 570 games",
    status: "inconclusive",
    primary: { label: "Profit (% per unit)", estimate: "+0.4", interval: "−2.7 to +3.7" },
    finding:
      "Probably not. The weight was fixed in advance from 2026, where the same idea had returned +7.2% on 558 positions. On nearly nine times as many it came out near zero, though a gain of up to 3.7% can't be ruled out.",
    exploratory: [
      "Nine in ten of these positions were unders. The overs lost 9.4% per unit (−19.0% to +0.4%).",
    ],
    sample: { n: 4876, unit: "positions" },
    report: `${REPO}/research/reports/props-v2.md`,
  },
  {
    id: "AL-2",
    title: "Does the player model know something the market doesn't, on more seasons?",
    question:
      "Given the prop market's price 1.5 hours before kickoff, does our model's disagreement help predict the result?",
    window: "2023–24, 570 games",
    status: "no claim",
    primary: {
      label: "Weight the model earns beside the market (0 = none, 1 = all)",
      estimate: "+0.022",
      interval: "−0.073 to +0.122",
    },
    finding:
      "No. The model earned a weight of about a quarter on 2026 weeks 1–9, but almost nothing here. Expected snaps made the projections more accurate on all four stats, and the market already knew as much.",
    exploratory: [],
    sample: { n: 13426, unit: "props" },
    report: `${REPO}/research/reports/props-v2.md`,
  },
  {
    id: "AL-3",
    title: "Player-prop prices better than Pinnacle's",
    question:
      "When a US sportsbook's prop price is at least 2% better than Pinnacle's fair price on the same line, is it profitable?",
    window: "2023–24, 570 games",
    status: "no claim",
    primary: { label: "Profit (% per unit)", estimate: "+2.1", interval: "+0.2 to +4.1" },
    finding:
      "Close, but not proven. The interval is above zero, but three tests were run together, and this one isn't strong enough to rule out luck across all three. It is the best lead so far and needs a test on seasons it hasn't seen.",
    exploratory: [
      "Both seasons were positive: +2.5% (+0.1% to +4.9%) in 2023 and +1.5% (−1.9% to +4.9%) in 2024.",
      "Limiting it to quotes updated within 5 minutes gave the same result: +2.0% (0.0% to +4.0%).",
      "Prices first seen 24 or 48 hours before kickoff were worth nothing extra by Pinnacle's last price; later ones were.",
    ],
    sample: { n: 7519, unit: "positions" },
    report: `${REPO}/research/reports/props-v2.md`,
  },
  {
    id: "AM-1",
    title: "Early spreads: our ratings and the best price together",
    question:
      "On Monday morning, when our ratings and the best US price together say a spread is worth at least 1%, does it hold up at Pinnacle's close?",
    window: "2021–24, 982 games with a line on Monday",
    status: "no claim",
    primary: {
      label: "Value at the close (% per unit)",
      estimate: "−0.2",
      interval: "−1.8 to +1.3",
    },
    finding:
      "No. With exact times, Monday's spread moves only 0.01 to 0.06 points toward our ratings for each point of disagreement. Earlier studies found about 0.23 using openers with no exact time, so most of that movement was probably over by Monday or came from results the opener hadn't seen.",
    exploratory: [],
    sample: { n: 173, unit: "positions" },
    report: `${REPO}/research/reports/early-lines.md`,
  },
  {
    id: "AM-2",
    title: "Early totals: our ratings and the best price together",
    question:
      "The same question for totals: does Monday's best US price, chosen with our ratings, hold up at Pinnacle's close?",
    window: "2021–24, 982 games with a line on Monday",
    status: "no claim",
    primary: {
      label: "Value at the close (% per unit)",
      estimate: "+1.3",
      interval: "+0.0 to +2.4",
    },
    finding:
      "Close, but not proven. Two tests were run together, and this one isn't strong enough to rule out luck across both. Totals do move toward our ratings, by 0.15 to 0.30 points per point.",
    exploratory: [
      "Only 1% of 200 deals of our totals to the wrong games did as well.",
      "The value was in unders: +2.3% (+1.0% to +3.6%). The best under in the other games was worth −2.7% (−3.4% to −2.0%).",
    ],
    sample: { n: 290, unit: "positions" },
    report: `${REPO}/research/reports/early-lines.md`,
  },
  {
    id: "AN-1",
    title: "Books slow to react to injury news",
    question:
      "In the 6 hours after a valued player is ruled out, does a US price at least 1% better than Pinnacle's hold up at the close?",
    window: "2020–24, 341 pieces of news",
    status: "inconclusive",
    primary: {
      label: "Value at the close (% per unit)",
      estimate: "+2.3",
      interval: "+0.3 to +4.9",
    },
    finding:
      "It met its rule, but on only 31 positions in five seasons, about six a year. It goes to a final test on unseen prices, and it is too rare to matter much alone.",
    exploratory: [],
    sample: { n: 31, unit: "positions" },
    report: `${REPO}/research/reports/injury-lag.md`,
  },
  {
    id: "AN-2",
    title: "Reacting at once to an injury report",
    question:
      "Is the best US spread against the injured team, at the first look after the news, worth taking whatever its price?",
    window: "2020–24, 341 pieces of news",
    status: "no claim",
    primary: {
      label: "Value at the close (% per unit)",
      estimate: "−2.2",
      interval: "−2.8 to −1.5",
    },
    finding:
      "No. The report itself is old news: the spread moved only 0.03 to 0.05 points in the next 6 hours. Inactive lists move it more, about 0.15 to 0.18 points within an hour, and US books keep pace with Pinnacle.",
    exploratory: [],
    sample: { n: 325, unit: "positions" },
    report: `${REPO}/research/reports/injury-lag.md`,
  },
  {
    id: "AO-1",
    title: "Smaller markets priced better than Pinnacle",
    question:
      "Longest receptions, touchdowns, team totals, first halves and alternate lines: does a price at least 2% better than Pinnacle's make money?",
    window: "2023–24, five sportsbooks",
    status: "inconclusive",
    primary: {
      label: "Profit per unit (%)",
      estimate: "−0.2",
      interval: "−5.7 to +5.5",
    },
    finding:
      "Too few prices to tell. They were worth more than they cost at Pinnacle's last price, but actual results swing widely in these markets. Only touchdowns go to the final test.",
    exploratory: [
      "Touchdowns: +3.1% (−4.9% to +11.3%) over 1,438 prices, worth +1.7% at Pinnacle's last price.",
      "Longest receptions: −1.8% (−9.7% to +6.4%). Team totals: −10.6% (−25.2% to +4.9%).",
    ],
    sample: { n: 2410, unit: "prices" },
    report: `${REPO}/research/reports/small-markets.md`,
  },
  {
    id: "AT-1",
    title: "A touchdown model beside Pinnacle's price",
    question:
      "Does a model built from play-by-play know anything about touchdown scorers that Pinnacle's anytime price doesn't?",
    window: "2023–24, both seasons scored by a fit on the other",
    status: "no claim",
    primary: {
      label: "Change in log loss from adding the model (below zero is better)",
      estimate: "−0.00002",
      interval: "−0.00030 to +0.00026",
    },
    finding:
      "No. The model is well calibrated by itself, but Pinnacle's price already holds everything it knows, so it isn't used.",
    exploratory: [
      "First touchdowns: +0.00022 (−0.00003 to +0.00046).",
      "By itself the model is worse than the price: +0.0094 for anytime and +0.0031 for first.",
    ],
    sample: { n: 9106, unit: "player-games" },
    report: `${REPO}/research/reports/scoring-model.md`,
  },
  {
    id: "AW-1",
    title: "Rain forecasts and closing totals",
    question:
      "When the National Weather Service gave a 50% or greater chance of rain the day before a game, did the closing total expect too many points?",
    window: "2000–2026, 5,230 open-air games in the United States",
    status: "discovery claim",
    primary: {
      label: "Return on the under at the closing total and price (%)",
      estimate: "+11.2",
      interval: "+3.0 to +19.2",
    },
    finding:
      "Yes, on history. Teams scored 2.1 points fewer against the total than in the season's other open-air games (−3.3 to −0.9), and the under won 57.4%. The claim was found on largely these games, so this checks it without confirming it. A forward record began on 2026-12-24 and is read after 40 and 80 games.",
    exploratory: [
      "Wind of 10 mph or more, registered beside it, isn't proven: +4.2% (−0.3% to +8.9%, a 97.5% interval) on 2,057 games.",
      "The last three seasons were weaker: 36 wins and 31 losses, +2.8%.",
      "A second copy of the forecasts with slightly different definitions gave +5.6% (−3.2% to +14.6%) for 2008–26, against +10.2% from ours.",
      "Totals of 37 or lower only broke even: 35 wins, 33 losses.",
    ],
    sample: { n: 503, unit: "games" },
    report: `${REPO}/research/reports/rain-totals.md`,
  },
  {
    id: "BJ-1",
    title: "A corrected value for sportsbook prices",
    question:
      "If a price's gap to Pinnacle is corrected with BetOnline, the other sportsbooks and who just moved, are the prices predicted to be worth 1% or more in the last 3 days worth that at the close?",
    window: "Locked on 2020–24, run once on the sealed 2025 season (285 games)",
    status: "claim",
    primary: {
      label: "Mean value at the close, 2025 (% per unit)",
      estimate: "+1.58",
      interval: "+0.49 to +2.66",
    },
    finding:
      "Yes. The prices were predicted to be worth +1.51% and were worth +1.58%. This is one season and an estimate at the closing price: actual results were +8.2% per unit, but anything from −8.4% to +26.3% fits. Limits on accounts and prices gone before an app opens aren't counted.",
    exploratory: [
      "The plain gap to Pinnacle overstates value. On 2020–24, prices 3% better than Pinnacle's were worth +0.1% (−0.4% to +0.6%) at the close when first seen.",
      "Under 6 hours before kickoff: +2.2% in 2025 (33 prices) and in the 2023–24 rehearsal (74).",
      "Prices 3 to 7 days before kickoff were worth about nothing in 2023–24, so the rule leaves them out.",
    ],
    sample: { n: 128, unit: "prices" },
    report: `${REPO}/research/reports/real-value.md`,
  },
  {
    id: "BK-1",
    title: "The corrected value earlier in the week and at longer odds",
    question:
      "Does the same locked rule also hold 3 to 7 days before kickoff, at a predicted value of 2% or more, or in the last 3 days at odds from ±200 to ±400?",
    window: "Rule from BJ-1 unchanged, run once on 2025 prices it had not been scored on",
    status: "no claim",
    primary: {
      label: "Mean value at the close of the added prices, 2025 (% per unit)",
      estimate: "−0.07",
      interval: "−2.13 to +1.88",
    },
    finding:
      "Not proven. The longer odds were worth −2.9% (−7.2% to +0.6%, 37 prices) and the early prices +1.4% (−0.7% to +3.6%, 71 prices). On 2023–24, where the version was chosen, the two together had looked worth +1.3%.",
    exploratory: [
      "Early in the week a bigger gap to Pinnacle was not a better one: on 2023–24, gaps of 5% or more were worth −1.9% (−4.0% to +0.1%) at the close.",
      "The test was small: a true value of +1.2% would have passed only about 3 times in 10.",
    ],
    sample: { n: 108, unit: "prices" },
    report: `${REPO}/research/reports/wider-value.md`,
  },
  {
    id: "BN-1",
    title: "Following Pinnacle's move by noon",
    question:
      "Is the side Pinnacle has moved toward since our first stored price worth taking at noon Eastern on game day, if the move never flipped?",
    window: "2020–24, spreads, totals and moneylines, best price at five sportsbooks",
    status: "no claim",
    primary: {
      label: "Mean value at Pinnacle's last pregame price (% per unit)",
      estimate: "−3.19",
      interval: "−3.40 to −2.99",
    },
    finding:
      "No. The side Pinnacle moved toward was worth no more than the other side (−3.09%), or than moves dealt to the wrong games (−3.26%). By noon the move is already in the price.",
    exploratory: [
      "With 4 or more other books having moved the same way: −3.14% (−3.35% to −2.93%, 1,174 prices).",
      "When the best price also beat Pinnacle's fair price: −0.10% (−0.94% to +0.67%), on only 79 prices. A larger check of the move beside our value rule runs on 2026 (MS-179).",
    ],
    sample: { n: 1328, unit: "prices" },
    report: `${REPO}/research/reports/pinnacle-leans.md`,
  },
  {
    id: "BR-1",
    title: "PrizePicks' lines against Pinnacle's",
    question:
      "When Pinnacle gives one side of a PrizePicks player line at least a 55% chance, does that side win more than the 54.3% that five flexible choices need?",
    window: "2024 season, four player stats, 6 and 1.5 hours before kickoff",
    status: "no claim",
    primary: {
      label: "Wins less the 54.3% needed to break even (percentage points)",
      estimate: "−0.4",
      interval: "−11.4 to +10.6",
    },
    finding:
      "Not proven, and the sample is small. PrizePicks and Pinnacle posted 11,492 lines on the same players, and only 76 sides reached 55%. They won 53.9% of the time.",
    exploratory: [
      "Sides at 54.3% to 55% won 57.9% (49.2% to 66.1%, 121 lines), which fits both luck and a small advantage.",
      "Underdog's lines under the same rule won 54.1% (44.0% to 64.0%, 98 lines).",
    ],
    sample: { n: 76, unit: "lines" },
    report: `${REPO}/research/reports/prizepicks-2024.md`,
  },
  {
    id: "BO-1",
    title: "Live prices during games",
    question:
      "During a game, is a sportsbook price 2% or more better than Pinnacle's, still there 30 seconds later, really worth more than it costs?",
    window: "2026 weeks 1–9, 136 games, game lines at five sportsbooks",
    status: "no claim",
    primary: {
      label: "Mean value at Pinnacle's price five minutes later (% per unit)",
      estimate: "+3.6",
      interval: "+1.8 to +5.4",
    },
    finding:
      "Not accepted. The number looks good, but the same prices did as well with other games' final scores (+4.8%), where they should earn nothing. Other sportsbooks valued them at +0.1% when they appeared, so Pinnacle was mostly grading itself. No live value is shown on the site.",
    exploratory: [
      "At halftime only: +1.6% (−2.2% to +5.1%, 189 prices).",
      "Half of these prices lasted 9 seconds or less, and 4% lasted a minute.",
      "Before kickoff, the average of Pinnacle, Novig and Kalshi was a little closer than Pinnacle alone to where nine other books ended: a typical miss of 0.87 points against 0.95.",
    ],
    sample: { n: 4534, unit: "prices" },
    report: `${REPO}/research/reports/live-betting.md`,
  },
  {
    id: "MS-177",
    title: "What is a boosted parlay worth?",
    question:
      "When a sportsbook adds 25% to a parlay's winnings, does our estimate of the best combination hold up at the closing price?",
    window: "104 days, 2020–24; same-game links fitted on 2018–21 and checked on 2022–24",
    status: "no claim",
    primary: {
      label:
        "Average per dollar of the best three legs with a 25% boost, at Pinnacle's closing price (%)",
      estimate: "+17.3",
      interval: "+15.9 to +18.6",
    },
    finding:
      "The estimate matched the close, and nearly all of the value is the boost: without one, three legs averaged −3.3%. Hypothetical results.",
    exploratory: [
      "One, two and four legs averaged +12.1%, +16.0% and +16.9% with the same boost.",
      "Results in one game move together, and one number per pair of kinds described that well for seven of eight kinds. Two touchdown scorers did not fit.",
    ],
    sample: { n: 438, unit: "parlays" },
    report: `${REPO}/research/reports/boosted-parlays.md`,
  },
  {
    id: "BM-1",
    title: "Prices crossed against Pinnacle",
    question:
      "When a sportsbook's price and Pinnacle's price on the other side would together return more than they cost, is the sportsbook's price a good one?",
    window: "Player props and side markets, 2025–26, five sportsbooks",
    status: "waiting for data",
    primary: null,
    finding:
      "Registered on December 31, 2026; it runs once, after the final test. The rule was chosen on 2023–24, where 877 prices were worth +2.9% (+2.3% to +3.4%) at Pinnacle's last price, so that result flatters it. Not proven yet.",
    exploratory: [],
    report: null,
  },
  {
    id: "BB-1",
    title: "Situations on player props",
    question:
      "Does any mix of role, rest, form, opponent, price or number of books make a player prop profitable at the best price?",
    window: "2023–24, eight stats, five sportsbooks",
    status: "no claim",
    primary: {
      label:
        "Return on unders with a line 15% above the player's average, when he had cleared it at most once in five games (%)",
      estimate: "−2.8",
      interval: "−8.7 to +3.1",
    },
    finding:
      "No. Of 3,027 rules with enough games, 6 looked strong in 2023, fewer than the 65 that luck alone would give, and none passed. The figure shown is the best of three ideas from a public search of NBA props. One season on each side can miss an advantage under about 5%.",
    exploratory: [
      "The other two ideas lost 9.0% and 6.4%.",
      "The best 1% of rules made +11.5% in 2023 and −2.9% in 2024.",
      "Every over lost 7.4% and every under lost 1.9%, 1.5 hours before kickoff.",
    ],
    sample: { n: 83152, unit: "prices" },
    report: `${REPO}/research/reports/prop-situations.md`,
  },
  {
    id: "BC-1",
    title: "Limit orders and automatic watching on exchanges",
    question:
      "Would leaving an order at a better price on Novig, ProphetX or Kalshi, or having a computer watch them, beat Pinnacle's last price after fees?",
    window: "2026, spreads, totals and moneylines",
    status: "no claim",
    primary: {
      label: "Value of an order left at a price worth +2%, once filled (%)",
      estimate: "−2.4",
      interval: "−2.9 to −2.0",
    },
    finding:
      "Not with limit orders. The history shows only fills where the market came to the order, and by then the price was no longer good. Fills it can't show would be better, so this is a floor.",
    exploratory: [
      "Taken within five seconds of appearing, +2% prices were worth +0.7% (+0.3 to +1.0). After 30 seconds the range includes zero, and after five minutes nothing was left.",
      "That gain appears only right after Pinnacle moves. A feed that runs a few seconds late would look the same, so it isn't a result to act on.",
      "Prices that contradict each other on one exchange were worth about half a percent on $8 to $47, for a few seconds.",
    ],
    sample: { n: 1062, unit: "fills" },
    report: `${REPO}/research/reports/exchange-orders.md`,
  },
  {
    id: "BD-2",
    title: "What coaches say about a player's role",
    question:
      "When a coach says a player will do more or less, do player props lag behind his words?",
    window: "2023–24, five sportsbooks",
    status: "no claim",
    primary: {
      label: "Return on overs after words of a bigger role, and unders after a smaller one (%)",
      estimate: "−0.1",
      interval: "−10.6 to +10.2",
    },
    finding:
      "Nothing to use. Of 23,404 quotes by coaches about a player, few said anything about his role: 197 player-weeks, too few for a firm answer. Prices never moved toward the words: the same props were worth −5.2% at Pinnacle's last price.",
    exploratory: [
      "Players promised more took 3.7 points more of the snaps than usual, and players promised less 1.0 more; both could be chance.",
      "Quotes come from the GDELT Project's open archive of online news.",
    ],
    sample: { n: 552, unit: "props" },
    report: `${REPO}/research/reports/coach-quotes.md`,
  },
  {
    id: "BF-1",
    title: "Teams that recently fell short of expectations",
    question:
      "Does the market underrate a team that has done worse against the spread than its opponent over its last eight games?",
    window: "1999–2024, nflverse closing spreads",
    status: "no claim",
    primary: {
      label:
        "Return on the team that fell shorter, when the averages differ by 5 points or more (%)",
      estimate: "−0.3",
      interval: "−3.9 to +3.4",
    },
    finding:
      "No. A study of 20 soccer leagues found such teams underpriced. In the NFL they finished 0.2 points behind the closing spread on average.",
    exploratory: [
      "The same idea on totals was positive but inside noise at every gap tried.",
      "Closing prices only: an early-week price could differ.",
    ],
    sample: { n: 2522, unit: "games" },
    report: `${REPO}/research/reports/shortfall.md`,
  },
];

const FOOTBALL_REPORTS = `${REPO}/apps/football/reports`;

// Phase 16 model and player studies (MS-063–068, ADRs 080–091), each pre-registered before it was computed.
// Model studies are judged against ratings-v1.1 or v1.2 out of sample; MS-067 and MS-068 use the rolling-origin
// protocol (test seasons 2019–26, intervals from resampling whole seasons).
export const MODEL_STUDIES: Study[] = [
  {
    id: "MS-063",
    title: "Quarterbacks and missing starters",
    question:
      "Do the model and the closing line under-adjust when a team's starting QB is out or many starters are missing?",
    window: "2016–24; factors fitted 2016–22, tested 2023–24",
    status: "no claim",
    primary: {
      label: "Actual minus closing margin, starting QB missing (points)",
      estimate: "−0.27",
      interval: "−1.31 to +0.73",
    },
    finding:
      "Teams missing their starting QB went 224–334 straight up but 285–263 against the close: the line prices it. The model needs no extra QB penalty. A new QB–head coach pairing passed the factor rule and is part of ratings-v1.2.",
    exploratory: [
      "Teams with six or more starters out went 36% straight up and 50% against the close.",
      "The QB–play-caller pairing also passed the rule but failed its sensitivity on sourced play-callers.",
    ],
    sample: { n: 559, unit: "games" },
    report: `${FOOTBALL_REPORTS}/ms063-qbs-and-starters.md`,
  },
  {
    id: "MS-064",
    title: "Long absences and returns",
    question:
      "Does counting an absence until the ratings have learned it, and crediting returns, beat a three-game window?",
    window: "2016–22 fit, 2023–24 test (570 games)",
    status: "no claim",
    primary: {
      label: "Δ margin MAE vs ratings-v1.1",
      estimate: "−0.056",
      interval: "−0.114 to +0.001",
    },
    finding:
      "It passed its adoption rule (both errors lower) but the interval touches zero, and 2025–26 show no gain. It is part of ratings-v1.2. Players on injured reserve who weren't designated to return played their first eligible game 14% of the time.",
    exploratory: ["Without the return credit: −0.032 (−0.057 to −0.005)."],
    sample: { n: 570, unit: "games" },
    report: `${FOOTBALL_REPORTS}/ms064-long-absences.md`,
  },
  {
    id: "MS-065",
    title: "Receivers by target share",
    question: "Does target share value a missing receiver better than snap share?",
    window: "2016–22 fit, 2023–24 test (570 games)",
    status: "no claim",
    primary: {
      label: "Δ margin MAE vs ratings-v1.1",
      estimate: "−0.006",
      interval: "−0.025 to +0.012",
    },
    finding:
      "Target share passed its rule by a hair and is part of ratings-v1.2. By targets, a WR1 such as Puka Nacua is worth about 1.9 points when he plays, against 0.8 by snaps. Running backs by touch share failed.",
    exploratory: [],
    sample: { n: 570, unit: "games" },
    report: `${FOOTBALL_REPORTS}/ms065-usage-shares.md`,
  },
  {
    id: "MS-066",
    title: "Advanced data for every position",
    question:
      "Do free advanced stats (Next Gen Stats, PFR, contracts, expected points) value players better, group by group?",
    window: "2018–22 fit, 2023–24 test (570 games)",
    status: "claim",
    primary: {
      label: "Δ log loss, offensive line by pass-protection plus-minus",
      estimate: "−0.0021",
      interval: "−0.0040 to −0.0003",
    },
    finding:
      "Only the offensive line's pass-protection plus-minus passed; it agrees with an on-field lineup plus-minus at r = +0.41. Receiver efficiency, QB CPOE, defensive measures, kickers and team pressure didn't. Built into a full version (ratings-v1.3) it failed its first gate.",
    exploratory: ["Δ margin MAE for the line measure: −0.028 (−0.062 to +0.006)."],
    sample: { n: 570, unit: "games" },
    report: `${FOOTBALL_REPORTS}/ms066-player-value.md`,
  },
  {
    id: "MS-067",
    title: "Player value for every position",
    question:
      "What is each player worth in points above replacement, from who was on the field, and does it improve the model?",
    window: "Lineups 2016–25; test seasons 2019–26 (2,182 games)",
    status: "no claim",
    primary: {
      label: "Δ margin MAE vs ratings-v1.2 (season blocks)",
      estimate: "−0.005",
      interval: "−0.096 to +0.075",
    },
    finding:
      "A lineup plus-minus with box-score priors gives every player a value in points per game above replacement and wins above replacement. The model's weight on it moves toward the expected −1 as seasons accumulate (+0.17 in 2019, −0.89 in 2026), so the values are on the right scale, but the gain isn't significant yet.",
    exploratory: [
      "Box-score model vs lineup plus-minus on the held-out 2023–25 seasons: QB r = +0.70, WR +0.42, OL +0.41, defenders about +0.2.",
      "Lineups 2023–25: FTN Data via nflverse (CC-BY-SA 4.0); player values derived from them are CC-BY-SA 4.0.",
    ],
    sample: { n: 2182, unit: "games" },
    report: `${FOOTBALL_REPORTS}/ms067-player-value.md`,
  },
  {
    id: "MS-068",
    title: "The model against the line",
    question:
      "When the model disagrees with the line, does the line move toward the model, and is the disagreement worth anything at the opener or the close?",
    window: "Openers 2019–21 and 2026 (966 games); closes 2019–26 (2,132 games)",
    status: "claim",
    primary: {
      label: "Move from open to close per point of disagreement (points)",
      estimate: "+0.38",
      interval: "+0.16 to +0.58",
    },
    finding:
      "The line moves toward the model in every season, and the closing-line value of taking the model's side at the opener grows with the disagreement. Confirmed on 2022–24 openers (Addendum AA): the move toward the model (+0.23 per point) and the line-movement model's closing-line value (+0.8 to +1.2 points) held; the return at 5+ points did not (+7.9%, interval −11.6% to +27.4%, 77 games). The move appears only from early openers: a mainstream book's weekly line shows little. At the close the disagreement is worth nothing. At exact Monday times and real prices (2021–24, ADR-138) the spread's move toward the model is almost gone (+0.01 to +0.06 per point), so most of this happened before the opener could be used.",
    exploratory: [
      "Quarter-Kelly sizing from a calibrated cover probability: +11% per unit staked against −1.9% flat (descriptive, hypothetical).",
      "A line-movement model predicts the move's direction 64% of the time on moves of half a point or more.",
    ],
    sample: { n: 966, unit: "games" },
    report: `${REPO}/research/reports/ms068-model-edge.md`,
  },
  {
    id: "MS-077",
    title: "Do the ratings find the champion?",
    question:
      "KenPom's final #1 is usually the champion. How well do MarketScope Ratings identify the Super Bowl winner, before the playoffs and after?",
    window:
      "2003–25, 23 champions and 265 playoff games (2003–15 from the ratings archive); descriptive, no claim rule (Addendum AB)",
    status: "no claim",
    primary: {
      label:
        "Log loss of the champion's pre-playoff probability minus a uniform guess among the field (negative = better)",
      estimate: "−0.23",
      interval: "−0.57 to +0.15",
    },
    finding:
      "Before the playoffs the eventual champion was top 5 in the ratings in 15 of 23 seasons but #1 only twice, and the simulation gave it 13.5% on average against 8.0% for a uniform guess. After the Super Bowl the champion is #1 in 8 of 23. Tables built on results rank it #1 far more often (Elo 17 of 23, win percentage 12 of 23), because they count the playoff wins themselves; that is most of KenPom's pattern. On every playoff game the ratings, Elo, SRS and market-implied ratings are within noise of each other (calling 63–66% of winners), and the close is best.",
    exploratory: [
      "In 7 of the 14 seasons where the champion ranked outside the top 3, someone other than its main QB started its last regular-season game (rest or injury, e.g. Denver 2015). A candidate for a future pre-registered factor, once its base rate among all contenders is known.",
      "Pre-playoff probabilities look calibrated: teams given 20–35% won 6 titles against 6.5 expected.",
    ],
    sample: { n: 23, unit: "seasons" },
    report: `${FOOTBALL_REPORTS}/champion-lens.md`,
  },
  {
    id: "MS-078",
    title: "Backup-QB games in the ratings",
    question:
      "Should the ratings learn less from games a team's established QB didn't start, all of them or only in the last two weeks of the regular season?",
    window: "Rolling origin 2019–26 (2,183 games) against ratings-v1.1",
    status: "no claim",
    primary: {
      label: "Δ margin MAE, last two weeks down-weighted (K2)",
      estimate: "−0.003",
      interval: "−0.007 to +0.001",
    },
    finding:
      "A backup's game is as informative as any other: on its own likelihood the model chose no down-weighting in every season. Down-weighting only the last two regular-season weeks helps by 0.003 points, which passes the rule but isn't significant. Backup or rested QBs don't explain why the end-of-season #1 differs from the champion.",
    exploratory: [
      "Starts by someone other than the established QB: 15.9% of team-games 2016–26; 2.1% in the last two regular-season weeks.",
    ],
    sample: { n: 2183, unit: "games" },
    report: `${FOOTBALL_REPORTS}/ms078-backup-qb.md`,
  },
];
