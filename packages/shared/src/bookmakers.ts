// Bookmakers come in layers:
// - Feeds: provider bookmaker keys we request and store separately (never merged).
// - Board books: the five columns on the odds board, and the ONLY books behind the consensus and
//   signals. Frozen (ADR-107): registered studies depend on them. Each column lists its feeds in
//   preference order and displays the first one present for a given event.
// - Shopping books: other books collected for price comparison and coverage. They never enter the
//   consensus or signals.
//
// - Reference books: stored for comparison and research, never bettable here. Pinnacle is collected
//   live since ADR-120, as the fair-price reference for our own snapshots.
//
// Hard Rock: the Arizona feed never returned an NFL quote (2026-10-16 to 2026-12-21), while the
// multi-state `hardrockbet` feed did, so its request slot went to Pinnacle (ADR-120). The board would
// still prefer the AZ feed if it had data (ADR-012).

export interface BookmakerInfo {
  /** The Odds API bookmaker key. */
  key: string;
  displayName: string;
  /** Provider region the book is listed under. Informational: the `bookmakers` request param ignores regions. */
  regionHint: string;
  /** Per provider docs (verified 2026-10-15): only available on paid Odds API plans. */
  paidPlanOnly: boolean;
}

/**
 * Whether a bettor in Arizona can use a book, from news and review sites (checked 2026-12-21): the
 * Department of Gaming's own operator list could not be read. Confirm in the app before relying on it.
 * - reported: listed among Arizona's sportsbooks.
 * - contested: a prediction market reported live in Arizona while the state disputes its legality.
 * - blocked: reported as unavailable in Arizona.
 */
export type ArizonaStatus = "reported" | "contested" | "blocked";

/** Every feed the collector requests. Keep ≤ 10 so a request costs one region-equivalent. */
export const COLLECTED_BOOKMAKERS: readonly BookmakerInfo[] = [
  { key: "draftkings", displayName: "DraftKings", regionHint: "us", paidPlanOnly: false },
  { key: "fanduel", displayName: "FanDuel", regionHint: "us", paidPlanOnly: false },
  { key: "betmgm", displayName: "BetMGM", regionHint: "us", paidPlanOnly: false },
  {
    key: "hardrockbet",
    displayName: "Hard Rock Bet (IN feed)",
    regionHint: "us2",
    paidPlanOnly: false,
  },
  // Shopping books (ADR-107). They fill the request up to ten keys, so they cost no extra credits.
  { key: "espnbet", displayName: "theScore Bet", regionHint: "us2", paidPlanOnly: false },
  { key: "betrivers", displayName: "BetRivers", regionHint: "us", paidPlanOnly: false },
  { key: "ballybet", displayName: "Bally Bet", regionHint: "us2", paidPlanOnly: false },
  { key: "kalshi", displayName: "Kalshi (exchange)", regionHint: "us_ex", paidPlanOnly: false },
  { key: "prophetx", displayName: "ProphetX (exchange)", regionHint: "us_ex", paidPlanOnly: false },
  // Reference only (ADR-120).
  { key: "pinnacle", displayName: "Pinnacle (reference)", regionHint: "eu", paidPlanOnly: false },
];

export const COLLECTED_BOOKMAKER_KEYS: readonly string[] = COLLECTED_BOOKMAKERS.map((b) => b.key);

/** Feeds we stopped requesting because they never returned a quote (ADR-120). */
export const RETIRED_BOOKMAKERS: readonly BookmakerInfo[] = [
  {
    key: "hardrockbet_az",
    displayName: "Hard Rock Bet (AZ)",
    regionHint: "us2",
    paidPlanOnly: false,
  },
];

/**
 * Books the live feed can't give us on the free plan. Their history comes from OddsPapi. Caesars was
 * requested until 2026-12-21, but the free plan never returned it (ADR-107).
 */
export const HISTORY_ONLY_BOOKMAKERS: readonly BookmakerInfo[] = [
  { key: "williamhill_us", displayName: "Caesars", regionHint: "us", paidPlanOnly: true },
];

/**
 * Reference books: stored for research (e.g. a sharp market for comparison) but never part
 * of the five-book board, its consensus, or contemporaneous signals (spec 2.6, 4.1).
 * From OddsPapi historical imports, and live since 2026-12-22 (ADR-120).
 */
export const REFERENCE_BOOKMAKERS: readonly BookmakerInfo[] = COLLECTED_BOOKMAKERS.filter(
  (b) => b.key === "pinnacle",
);

/**
 * Books stored only as minute-level line moves (MS-042, `line_moves`), never as snapshots:
 * market makers used as references for the sharp-market studies. Sourced from OddsPapi.
 */
export const LINE_MOVE_ONLY_BOOKMAKERS: readonly BookmakerInfo[] = [
  { key: "circa", displayName: "Circa (reference)", regionHint: "oddspapi", paidPlanOnly: false },
  {
    key: "bookmaker_eu",
    displayName: "Bookmaker.eu (reference)",
    regionHint: "oddspapi",
    paidPlanOnly: false,
  },
  // Exchange (MS-051): top-of-book prices set by other traders, low margin. Kalshi and ProphetX have
  // moves too, and are collected live.
  { key: "novig", displayName: "Novig (exchange)", regionHint: "oddspapi", paidPlanOnly: false },
];

export interface BoardBook {
  id: string;
  displayName: string;
  /** Feed keys in preference order; the first one present for an event is displayed. */
  feeds: readonly string[];
}

/** The five columns of the odds board, in display order. Frozen: see the note at the top. */
export const BOARD_BOOKS: readonly BoardBook[] = [
  { id: "draftkings", displayName: "DraftKings", feeds: ["draftkings"] },
  { id: "fanduel", displayName: "FanDuel", feeds: ["fanduel"] },
  { id: "betmgm", displayName: "BetMGM", feeds: ["betmgm"] },
  { id: "caesars", displayName: "Caesars", feeds: ["williamhill_us"] },
  { id: "hardrock", displayName: "Hard Rock Bet", feeds: ["hardrockbet_az", "hardrockbet"] },
];

/** Books collected for price comparison and coverage only: never in the consensus or signals. */
export const SHOPPING_BOOKS: readonly BoardBook[] = [
  { id: "thescore", displayName: "theScore Bet", feeds: ["espnbet"] },
  { id: "betrivers", displayName: "BetRivers", feeds: ["betrivers"] },
  { id: "ballybet", displayName: "Bally Bet", feeds: ["ballybet"] },
  { id: "kalshi", displayName: "Kalshi", feeds: ["kalshi"] },
  { id: "prophetx", displayName: "ProphetX", feeds: ["prophetx"] },
];

export const SHOPPING_FEED_KEYS: ReadonlySet<string> = new Set(
  SHOPPING_BOOKS.flatMap((b) => b.feeds),
);

/**
 * The live checker's ten feeds (MS-117, ADR-134): sportsbooks reported in Arizona, and Pinnacle. Ten named
 * books cost one region, so a check costs three credits. Caesars and Fanatics need a paid plan.
 */
export const LIVE_BOOKS: readonly { id: string; displayName: string; feed: string }[] = [
  { id: "draftkings", displayName: "DraftKings", feed: "draftkings" },
  { id: "fanduel", displayName: "FanDuel", feed: "fanduel" },
  { id: "betmgm", displayName: "BetMGM", feed: "betmgm" },
  { id: "caesars", displayName: "Caesars", feed: "williamhill_us" },
  { id: "hardrock", displayName: "Hard Rock Bet", feed: "hardrockbet" },
  { id: "thescore", displayName: "theScore Bet", feed: "espnbet" },
  { id: "betrivers", displayName: "BetRivers", feed: "betrivers" },
  { id: "ballybet", displayName: "Bally Bet", feed: "ballybet" },
  { id: "fanatics", displayName: "Fanatics", feed: "fanatics" },
];
export const LIVE_FEED_KEYS: readonly string[] = [...LIVE_BOOKS.map((b) => b.feed), "pinnacle"];

/** Every book a user can mark as theirs. The last group has no live prices on our plan yet. */
export const MY_BOOK_OPTIONS: readonly { id: string; displayName: string; live: boolean }[] = [
  ...[...BOARD_BOOKS, ...SHOPPING_BOOKS].map((b) => ({
    id: b.id,
    displayName: b.displayName,
    live: b.feeds.some((f) => COLLECTED_BOOKMAKER_KEYS.includes(f)),
  })),
  { id: "bet365", displayName: "bet365", live: false },
  { id: "fanatics", displayName: "Fanatics", live: false },
  { id: "polymarket_us", displayName: "Polymarket US", live: false },
];

/** Books to shop at: the registered ones, or the five board books until any have been marked. */
export function myBookIds(marked: Readonly<Record<string, string>>): string[] {
  if (Object.keys(marked).length === 0) return BOARD_BOOKS.map((b) => b.id);
  return MY_BOOK_OPTIONS.map((b) => b.id).filter((id) => marked[id] === "registered");
}

/** By board or shopping book id. */
export const ARIZONA_STATUS: Readonly<Record<string, ArizonaStatus>> = {
  draftkings: "reported",
  fanduel: "reported",
  betmgm: "reported",
  caesars: "reported",
  hardrock: "reported",
  thescore: "reported",
  betrivers: "reported",
  ballybet: "reported",
  kalshi: "contested",
  prophetx: "contested",
};

/** Every book with stored prices, each key once. */
export const KNOWN_BOOKMAKERS: readonly BookmakerInfo[] = [
  ...COLLECTED_BOOKMAKERS,
  ...RETIRED_BOOKMAKERS,
  ...HISTORY_ONLY_BOOKMAKERS,
  ...LINE_MOVE_ONLY_BOOKMAKERS,
];

export function getBookmakerInfo(key: string): BookmakerInfo | undefined {
  return KNOWN_BOOKMAKERS.find((b) => b.key === key);
}
