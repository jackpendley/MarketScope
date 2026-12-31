import { createServer } from "node:http";

// Stands in for Claude and The Odds API in the browser tests, so they cost nothing and need no key. Every
// player, price and offer here is SYNTHETIC. Started by playwright.config.ts.
export const STUB_PORT = 3201;

const book = (key: string, markets: unknown[]) => ({ key, title: key, markets });

function answerOdds(path: string, markets: string[]) {
  const now = Date.now();
  const market = (key: string, outcomes: unknown[]) => ({
    key,
    last_update: new Date(now - 60_000).toISOString(),
    outcomes,
  });
  const games = [
    ["Detroit Lions", "Green Bay Packers"],
    ["Kansas City Chiefs", "Denver Broncos"],
    ["Buffalo Bills", "Miami Dolphins"],
    ["Seattle Seahawks", "Arizona Cardinals"],
    ["Chicago Bears", "Minnesota Vikings"],
  ].map(([home, away], i) => ({
    id: `stub-${i}`,
    sport_key: "americanfootball_nfl",
    commence_time: new Date(now + (20 + i) * 3_600_000).toISOString(),
    home_team: home!,
    away_team: away!,
  }));
  if (path.endsWith("/events/")) return { body: games, credits: 0 };

  const id = path.match(/\/events\/([^/]+)\/odds/)?.[1];
  if (id) {
    const game = games.find((g) => g.id === id);
    if (!game) return { body: slipOdds(id, markets, market), credits: markets.length };
    const scorer = (name: string, price: number, player: string) => ({
      name,
      price,
      description: player,
    });
    const td = (key: string, outcomes: unknown[]) =>
      book(key, [market("player_anytime_td", outcomes)]);
    const [a, b] = [`Synthetic Back ${id.at(-1)}`, `Synthetic Receiver ${id.at(-1)}`];
    const bookmakers = [
      td("pinnacle", [
        scorer("Yes", 120, a!),
        scorer("No", -150, a!),
        scorer("Yes", 250, b!),
        scorer("No", -330, b!),
      ]),
      td("draftkings", [scorer("Yes", 135, a!), scorer("Yes", 270, b!)]),
      td("fanduel", [scorer("Yes", 130, a!), scorer("Yes", 290, b!)]),
    ];
    return { body: { ...game, bookmakers }, credits: 1 };
  }
  const winner = (key: string, home: number, away: number) => (g: (typeof games)[number]) =>
    book(key, [
      market("h2h", [
        { name: g.home_team, price: home },
        { name: g.away_team, price: away },
      ]),
    ]);
  const books = [
    winner("pinnacle", -150, 135),
    winner("draftkings", -145, 130),
    winner("fanduel", -155, 140),
  ];
  return {
    body: games.map((g) => ({ ...g, bookmakers: books.map((b) => b(g)) })),
    credits: 3,
  };
}

/** Pinnacle's prices for the players of a game in the seeded database, for the slip check. */
function slipOdds(
  id: string,
  markets: string[],
  market: (key: string, outcomes: unknown[]) => unknown,
) {
  const pair = (description: string, point: number) =>
    ["Over", "Under"].map((name) => ({ name, description, price: -110, point }));
  const posted: Record<string, unknown[]> = {
    player_pass_yds: pair("Synthetic Slip Passer", 245.5),
    player_reception_yds: pair("Synthetic Slip Receiver", 59.5),
  };
  return {
    ...{ id, sport_key: "americanfootball_nfl", commence_time: new Date().toISOString() },
    ...{ home_team: "Synthetic Home", away_team: "Synthetic Away" },
    bookmakers: [
      book(
        "pinnacle",
        markets.map((key) => market(key, posted[key] ?? [])),
      ),
    ],
  };
}

const offer = (over: object) => ({
  book: "draftkings",
  title: "Synthetic boost",
  kind: "single",
  percent: 25,
  maxStake: null,
  maxExtra: null,
  minOdds: null,
  minLegs: null,
  minLegOdds: null,
  markets: [],
  games: [],
  teams: [],
  players: [],
  gameDay: null,
  expires: null,
  ...over,
});
const READING = {
  boosts: [
    offer({ title: "Synthetic Any Bet Boost", minOdds: -200 }),
    offer({
      book: "fanduel",
      title: "Synthetic Touchdown Boost",
      percent: 30,
      markets: ["anytime_td"],
      maxStake: 10,
    }),
    offer({ title: "Synthetic Parlay Boost", kind: "parlay", percent: 50, minLegs: 3 }),
    offer({ book: null, title: "Synthetic Cropped Boost", percent: 20 }),
  ],
  skipped: [{ title: "Synthetic Hoops Boost", reason: "other_sport" }],
};

const SLIP_LEG = { team: null, player: null, side: null, line: null };
const SLIP = {
  ...{ book: "draftkings", sameGame: true, teams: ["Bills", "Dolphins"] },
  ...{ price: 200, boostedPrice: 500, stake: 10 },
  legs: [
    {
      ...{ ...SLIP_LEG, bet: "passing_yards", player: "Synthetic Slip Passer" },
      ...{ side: "over", line: 245.5 },
    },
    {
      ...{ ...SLIP_LEG, bet: "receiving_yards", player: "Synthetic Slip Receiver" },
      ...{ side: "over", line: 59.5 },
    },
  ],
};

createServer((req, res) => {
  const url = new URL(req.url!, "http://localhost");
  const send = (body: unknown, headers: Record<string, string> = {}) => {
    res.writeHead(200, { "content-type": "application/json", ...headers });
    res.end(JSON.stringify(body));
  };
  let asked = "";
  req.on("data", (chunk) => (asked += chunk));
  req.on("end", () => {
    if (url.pathname === "/v1/messages")
      send({
        id: "msg_stub",
        type: "message",
        role: "assistant",
        model: "claude-opus-5-6",
        content: [
          {
            type: "text",
            text: JSON.stringify(asked.includes("screenshot of one bet slip") ? SLIP : READING),
          },
        ],
        stop_reason: "end_turn",
        stop_sequence: null,
        usage: { input_tokens: 1, output_tokens: 1 },
      });
    else if (url.pathname.startsWith("/v4/")) {
      const { body, credits } = answerOdds(
        url.pathname,
        url.searchParams.get("markets")?.split(",") ?? [],
      );
      send(body, { "x-requests-last": String(credits), "x-requests-remaining": "450" });
    } else send({ ok: true });
  });
}).listen(STUB_PORT);
