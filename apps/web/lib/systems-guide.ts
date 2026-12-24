// Plain-language descriptions of every paper strategy (MS-103). The rules are the registered ones
// (research/PREREGISTRATION.md, Addenda E, F and N, and ADR-089); numbers come from the generated files.

import f10 from "./generated/f10-model.json";
import catalog from "./generated/systems-catalog.json";
import wong from "./generated/wong-teasers.json";

export interface SystemGuide {
  id: string;
  /** What it picks, exactly. */
  rule: string;
  /** Why someone would expect it to work. */
  idea: string;
  /** What our tests found. */
  evidence: string;
  /** Only for systems that need a longer explanation. */
  more?: readonly string[];
}

const pct = (x: number) => `${(100 * x).toFixed(1)}%`;
const signed = (x: number) => `${x < 0 ? "−" : "+"}${Math.abs(100 * x).toFixed(1)}%`;

/** "50.8% of 992 bets won in 2016–25, a return of −2.9% at −110." */
function record(id: string): string {
  const s = catalog.systems.find((x) => x.id === id)!;
  const from = id === "F10" ? "2018" : "2016";
  return `${pct(s.rate)} of ${s.decided} bets won in ${from}–25 (${pct(catalog.breakEven)} needed at −110), a return of ${signed(s.roi)}.`;
}

/** What F10 leans on, largest effect first: its live fit on every season since 2016. */
export const F10_EFFECTS = f10.effects;
export const F10_FIT = {
  seasons: `${f10.seasons[0]}–${String(f10.seasons[1]).slice(2)}`,
  games: f10.games,
};

export const SYSTEM_GUIDES: readonly SystemGuide[] = [
  {
    id: "wong-V0",
    rule: "A two-team, six-point teaser. Each leg is a favorite of 7.5 to 8.5 moved down to 1.5 to 2.5, or an underdog of 1.5 to 2.5 moved up to 7.5 to 8.5.",
    idea: "NFL games end with a margin of 3 or 7 more than any other. These are the only lines where six points cross both numbers, so the points are worth the most here. Stanford Wong described it in 2001.",
    evidence: `${pct(wong.primary.rate)} of ${wong.primary.legs} legs won in 2016–25. That is above the ${pct(wong.breakEven["-120"])} needed at −120 and level with the ${pct(wong.breakEven["-135"])} needed at −135, so the price decides whether it is worth betting.`,
  },
  {
    id: "wong-V1",
    rule: "The same teaser, only in games with a total of 49 or less.",
    idea: "In a low-scoring game each point matters more, so six extra points should cover more of the possible results.",
    evidence: `${pct(wong.variants.V1.value)} of ${wong.variants.V1.legs} legs won in 2016–25. Slightly better than every Wong leg, but within luck.`,
  },
  {
    id: "wong-V2",
    rule: "The same teaser, in games with a total of 49 or less, using road teams only.",
    idea: "Road underdogs were the best-performing group in older published studies.",
    evidence: `${pct(wong.variants.V2.value)} of ${wong.variants.V2.legs} legs won in 2016–25, but the rate fell in 2024–25, and few games qualify.`,
  },
  {
    id: "wong-model",
    rule: "Any team whose six-point teased line our margin model gives at least a 74.5% chance, whatever its line.",
    idea: "Wong's line ranges are a shortcut. Pricing each leg from past margins, with the game's spread and total, should find the same legs and drop the weak ones.",
    evidence:
      "74.5% of 243 legs won in 2023–25, exactly the rate needed at −125. The model expected 76.7%, so it is slightly too confident, and it mostly picks the same legs.",
  },
  {
    id: "model-edge-open-3",
    rule: "Compare our ratings model with the first line we see for a game. If they differ by 3 points or more, take the model's side at that first line.",
    idea: "Early lines take small bets and move as information arrives. If the model knows something early, the line should move its way before kickoff.",
    evidence:
      "The line did move toward the model in every season tested, and again in 2022–24 data we had not used. That shows information, not profit: returns at this size are within luck.",
  },
  {
    id: "model-edge-open-5",
    rule: "The same, but only when the model and the first line differ by 5 points or more.",
    idea: "Bigger disagreements should carry bigger edges.",
    evidence:
      "+26% on its first 59 bets, then +7.9% on 77 bets in new data, which is within luck. The best lead we have on sides, still unproven.",
  },
  {
    id: "model-edge-open-prop",
    rule: "Take the model's side whenever it differs from the first line by 1 point or more, and stake more when the gap is larger (up to 2 units).",
    idea: "Spreads the bet over every disagreement, so one season says more about whether the model works.",
    evidence: "+3.4% per unit staked in the backtest, within luck. Tracked for information.",
  },
  {
    id: "rain-under",
    rule: "Take the under in open-air US games when the National Weather Service's forecast from the day before gives a 50% or greater chance of rain during the game, at 35°F or warmer.",
    idea: "Rain lowers scoring by more than the total moves. In these games the total closed 0.6 points lower than in other outdoor games, but teams scored 2.7 points fewer.",
    evidence:
      "57.4% of 493 decided games won in 2000–2026, a return of +11.2% (97.5% range +1.8% to +20.1%). These are mostly the games the idea came from, so this supports it without confirming it.",
    more: [
      "The last three seasons were weaker: 36 wins and 31 losses, a return of +2.8%.",
      "Unders at totals of 37 or lower only broke even (35 wins, 33 losses). We looked at that split after the test, so the rule doesn't use it.",
      "A second copy of the forecasts, built with slightly different definitions, gave +5.6% for 2008–26 instead of our +10.2%. Expect less than the headline number.",
    ],
  },
  {
    id: "F1",
    rule: "Bet the home team whenever it is an underdog.",
    idea: "Bettors like favorites and road favorites look safe, so home underdogs might get a point too many.",
    evidence: record("F1"),
  },
  {
    id: "F2",
    rule: "Bet the underdog in every division game.",
    idea: "Division rivals meet twice a year and know each other well, which should keep games closer than the line.",
    evidence: record("F2"),
  },
  {
    id: "F3",
    rule: "Bet any underdog of 7 points or more.",
    idea: "Teams far ahead stop scoring and let the clock run, so big favorites might win without covering.",
    evidence: record("F3"),
  },
  {
    id: "F4",
    rule: "Bet the team coming off a bye when its opponent isn't.",
    idea: "An extra week to rest and prepare, against a team without one.",
    evidence: record("F4"),
  },
  {
    id: "F5",
    rule: "Bet the home team when the road team is on a short week.",
    idea: "Travel plus fewer days to recover should hurt the visitors.",
    evidence: record("F5"),
  },
  {
    id: "F6",
    rule: "Bet the home team when kickoff is 10:30 am or earlier by the road team's body clock, such as a West Coast team at 1 pm Eastern.",
    idea: "Players perform worse early in their own day.",
    evidence: record("F6"),
  },
  {
    id: "F7",
    rule: "Bet the under in every division game.",
    idea: "Familiar opponents defend each other better, so scores should come in lower.",
    evidence: record("F7"),
  },
  {
    id: "F8",
    rule: "Bet the under in games that kick off at 7 pm Eastern or later.",
    idea: "The public bets overs in the games it watches most, which could push night totals too high.",
    evidence: `${record("F8")} The best of the ten, but with ten systems one looking this good by luck is normal, and it won only 51.2% in 2024–25.`,
  },
  {
    id: "F9",
    rule: "Bet the under when the total is 50 or more.",
    idea: "Very high totals might overshoot, because recent high scores are easy to remember.",
    evidence: record("F9"),
  },
  {
    id: "F10",
    rule: "A machine-learning model gives each team a chance of covering the spread. Bet a side when that chance is 55% or more.",
    idea: "The simple systems each use one situation. F10 learns from all of them together: 14 facts about rest, travel, kickoff time, the spread and the total.",
    evidence: `${record("F10")} It did worse than a coin flip after costs, so a good run this season is more likely luck than skill.`,
    more: [
      "How it works: a logistic regression. It gives each fact a weight, adds them up and turns the sum into a probability. Before each season it is refitted on every earlier season, so it never sees the games it predicts.",
      "What it doesn't know: how good the teams are, who is injured, or what other books are charging. The spread already covers team strength, so it only looks for situations the spread gets wrong.",
      "Why it struggles: those situations are public, so the line already includes most of them. What is left is small, and the model often mistakes luck in past seasons for a pattern.",
    ],
  },
];

const BY_ID = new Map(SYSTEM_GUIDES.map((g) => [g.id, g]));
export const systemGuide = (id: string): SystemGuide | undefined => BY_ID.get(id);
