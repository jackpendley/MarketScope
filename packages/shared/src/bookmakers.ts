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
 * Books the free plan can't give us, so our snapshots lack them. The live checker's paid plan has their current
 * prices (ADR-179), and their history comes from OddsPapi.
 */
export const HISTORY_ONLY_BOOKMAKERS: readonly BookmakerInfo[] = [
  { key: "williamhill_us", displayName: "Caesars", regionHint: "us", paidPlanOnly: true },
  { key: "fanatics", displayName: "Fanatics", regionHint: "us", paidPlanOnly: true },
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
  { id: "fanatics", displayName: "Fanatics", feeds: ["fanatics"] },
  { id: "kalshi", displayName: "Kalshi", feeds: ["kalshi"] },
  { id: "prophetx", displayName: "ProphetX", feeds: ["prophetx"] },
];

export const SHOPPING_FEED_KEYS: ReadonlySet<string> = new Set(
  SHOPPING_BOOKS.flatMap((b) => b.feeds),
);

export interface LiveBook {
  id: string;
  displayName: string;
  feed: string;
  /** The value rule was tested at this book (BJ-1, ADR-176). The others wait for BL-4 (ADR-179). */
  tested: boolean;
}

/** Every book an Arizona bettor can use that our paid feed carries. Their live prices are valued (ADR-179). */
export const LIVE_BOOKS: readonly LiveBook[] = [
  { id: "draftkings", displayName: "DraftKings", feed: "draftkings", tested: true },
  { id: "fanduel", displayName: "FanDuel", feed: "fanduel", tested: true },
  { id: "betmgm", displayName: "BetMGM", feed: "betmgm", tested: true },
  { id: "caesars", displayName: "Caesars", feed: "williamhill_us", tested: true },
  { id: "hardrock", displayName: "Hard Rock Bet", feed: "hardrockbet", tested: true },
  { id: "thescore", displayName: "theScore Bet", feed: "espnbet", tested: false },
  { id: "betrivers", displayName: "BetRivers", feed: "betrivers", tested: false },
  { id: "ballybet", displayName: "Bally Bet", feed: "ballybet", tested: false },
  { id: "fanatics", displayName: "Fanatics", feed: "fanatics", tested: false },
  { id: "kalshi", displayName: "Kalshi", feed: "kalshi", tested: false },
  { id: "prophetx", displayName: "ProphetX", feed: "prophetx", tested: false },
];
export const TESTED_BOOKS: ReadonlySet<string> = new Set(
  LIVE_BOOKS.filter((b) => b.tested).map((b) => b.id),
);

/** The nine feeds the frozen rule judges a price from. No other feed may move its answer (ADR-176). */
export const RULE_FEEDS: readonly string[] = [
  ...LIVE_BOOKS.filter((b) => b.tested).map((b) => b.feed),
  "espnbet",
  "betrivers",
  "betonlineag",
  "pinnacle",
];
/** What the live checker requests. Every ten named books cost three credits, so these cost six a check. */
export const LIVE_FEED_KEYS: readonly string[] = [
  ...new Set([...RULE_FEEDS, ...LIVE_BOOKS.map((b) => b.feed)]),
];

/** Books with no feed of their own that post another book's odds. Desert Diamond matched Bally Bet at 91 of 92 lines on 2026-12-30. */
export const SAME_ODDS: Readonly<Record<string, string>> = { desertdiamond: "ballybet" };

/** Every book a user can mark as theirs. The last group has no feed. */
export const MY_BOOK_OPTIONS: readonly { id: string; displayName: string; live: boolean }[] = [
  ...[...BOARD_BOOKS, ...SHOPPING_BOOKS].map((b) => ({
    id: b.id,
    displayName: b.displayName,
    live: b.feeds.some((f) => LIVE_FEED_KEYS.includes(f)),
  })),
  { id: "bet365", displayName: "bet365", live: false },
  { id: "desertdiamond", displayName: "Desert Diamond", live: false },
  { id: "betcris", displayName: "BetCris", live: false },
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
  fanatics: "reported",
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
