import { openSection } from "./nav";
import { expect, test, type Page } from "@playwright/test";
import { MEMBER_STORAGE_STATE, ZONE } from "./e2e-user";

const gameTables = (page: Page) => page.locator("section[aria-labelledby^='evt-']");

test.describe("odds board", () => {
  test("loads synthetic games grouped by date with an honest banner", async ({ page }) => {
    await page.goto("/nfl");
    await expect(page.getByRole("heading", { name: "NFL Odds Board" })).toBeVisible();
    await expect(page.getByText("Synthetic data: not real odds.")).toBeVisible();
    await expect(page.getByText(/collected periodically \(not live odds\)/)).toBeVisible();
    await expect(gameTables(page)).toHaveCount(3);
  });

  test("marks books that are missing from the feed", async ({ page }) => {
    await page.goto("/nfl");
    const first = gameTables(page).first();
    const caesars = first.getByRole("columnheader", { name: /Caesars/ });
    await expect(caesars).toContainText("not in feed");
  });

  test("filters by team, market, and sportsbook via the URL", async ({ page }) => {
    await page.goto("/nfl");
    await page.getByLabel("Team").fill("Packers");
    await page.getByLabel("Market").selectOption("spreads");
    await page.getByRole("checkbox", { name: "FanDuel" }).uncheck();
    await page.getByRole("button", { name: "Apply" }).click();

    await expect(page).toHaveURL(/q=Packers/);
    await expect(gameTables(page)).toHaveCount(1);
    const table = gameTables(page).first();
    await expect(table.getByRole("heading")).toContainText("Green Bay Packers");
    await expect(table.getByText("Moneyline")).toHaveCount(0);
    await expect(table.getByRole("columnheader", { name: /FanDuel/ })).toHaveCount(0);
    await expect(table.getByRole("columnheader", { name: /DraftKings/ })).toBeVisible();
  });

  test("shows an empty state when no team matches", async ({ page }) => {
    await page.goto("/nfl?q=Nonexistent");
    await expect(page.getByText(/No games match/)).toBeVisible();
  });
});

test.describe("game detail and history", () => {
  test("opens a game, shows coverage, and links to line history", async ({ page }) => {
    await page.goto("/nfl");
    await gameTables(page).first().getByRole("link").first().click();
    await expect(page).toHaveURL(/\/nfl\/games\/[0-9a-f-]{36}$/);
    await expect(page.getByRole("heading", { name: "Feed coverage" })).toBeVisible();
    await expect(page.getByRole("row", { name: /theScore Bet espnbet/ })).toContainText(
      "never returned",
    );

    await page.getByRole("link", { name: /Open market replay/ }).click();
    await expect(page).toHaveURL(/\/history$/);
    await expect(page.getByRole("heading", { name: /Market replay/ })).toBeVisible();
  });

  test("renders stepped charts, a movement timeline, and gaps; legend toggles books", async ({
    page,
  }) => {
    await page.goto("/nfl");
    await gameTables(page).first().getByRole("link").first().click();
    await page.getByRole("link", { name: /Open market replay/ }).click();

    const charts = page.locator("figure:not(#line-moves figure)");
    await expect(charts).toHaveCount(2); // spread line + price
    await expect(charts.first().locator(".recharts-line").first()).toBeVisible();
    await expect(page.getByRole("heading", { name: /Movement timeline/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Data gaps" })).toBeVisible();

    const dk = page
      .getByRole("group", { name: "Sportsbooks shown in charts", exact: true })
      .getByRole("button", { name: "DraftKings", exact: true });
    const linesBefore = await charts.first().locator(".recharts-line").count();
    await dk.click();
    await expect(dk).toHaveAttribute("aria-pressed", "false");
    await expect(charts.first().locator(".recharts-line")).toHaveCount(linesBefore - 1);
  });

  test("moneyline history shows only the price chart", async ({ page }) => {
    await page.goto("/nfl");
    await gameTables(page).first().getByRole("link").first().click();
    await expect(page).toHaveURL(/\/nfl\/games\/[0-9a-f-]{36}$/);
    await page.goto(`${page.url()}/history?market=h2h`);
    await expect(page.locator("figure:not(#line-moves figure)")).toHaveCount(1);
    await expect(page.locator("#line-moves figure")).toHaveCount(1);
  });

  test("minute-level line moves: reference books, ranges, and who posted a number first", async ({
    page,
  }) => {
    await page.goto("/nfl");
    await gameTables(page).first().getByRole("link").first().click();
    await page.getByRole("link", { name: /Open market replay/ }).click();

    const panel = page.locator("#line-moves");
    await expect(panel.getByRole("heading", { name: /Minute-level line moves/ })).toBeVisible();
    await expect(panel.locator("figure")).toHaveCount(2);
    await expect(panel.getByRole("button", { name: /Pinnacle \(reference\)/ })).toBeVisible();

    const fortnight = panel.getByRole("button", { name: "Final 14 days" });
    await fortnight.click();
    await expect(fortnight).toHaveAttribute("aria-pressed", "true");
    const log = panel.getByRole("table");
    await expect(log.getByRole("cell", { name: "First", exact: true }).first()).toBeVisible();
    // Synthetic data: the Pinnacle copy moves 25 minutes before DraftKings.
    await expect(log.getByRole("row").filter({ hasText: "DraftKings" }).first()).toContainText(
      "Pinnacle, 25 min earlier",
    );
  });

  test("unknown games return the not-found page", async ({ page }) => {
    const res = await page.goto("/nfl/games/00000000-0000-4000-8000-000000000000");
    expect(res?.status()).toBe(404);
    await expect(page.getByRole("heading", { name: "Game not found" })).toBeVisible();
  });
});

test("data health endpoint reports the seeded runs", async ({ request }) => {
  const res = await request.get("/api/health/data");
  expect(res.ok()).toBe(true);
  const { data } = await res.json();
  expect(data.status).toBe("ok");
  expect(data.recentRuns.length).toBeGreaterThan(0);
  expect(data.datasets.lineMoves.status).toMatch(/^(ok|gaps)$/);
  expect(typeof data.datasets.results.pastKickoffWithoutScore).toBe("number");
});

test.describe("market replay", () => {
  async function openReplay(page: Page) {
    await page.goto("/replay");
    await expect(page.getByRole("heading", { name: "Market Replay" })).toBeVisible();
    const replayLinks = page.getByRole("link", { name: "Replay →", exact: true });
    await expect(replayLinks).toHaveCount(3);
    await replayLinks.first().click();
    await expect(page.getByRole("heading", { name: /Market replay/ })).toBeVisible();
  }

  test("stepping the cursor back changes the replay time and market state", async ({ page }) => {
    await openReplay(page);
    const time = page.getByTestId("replay-time");
    await expect(page.getByText("latest", { exact: true })).toBeVisible();
    const latest = await time.textContent();

    await page.getByRole("button", { name: "Previous snapshot" }).click();
    await expect(time).not.toHaveText(latest!);
    await expect(page.getByText(/Snapshot \d+ of \d+/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Latest" })).toBeEnabled();

    await page.getByRole("button", { name: "Latest" }).click();
    await expect(time).toHaveText(latest!);
  });

  test("the slider is keyboard operable", async ({ page }) => {
    await openReplay(page);
    const slider = page.getByRole("slider", { name: "Replay time" });
    const before = await page.getByTestId("replay-time").textContent();
    await slider.focus();
    await page.keyboard.press("Home");
    await expect(page.getByTestId("replay-time")).not.toHaveText(before!);
    // At the first snapshot most books have only just been observed: consensus may or may not
    // form, but the panel must always explain itself.
    await expect(page.getByTestId("replay-consensus")).toBeVisible();
  });

  test("clicking a movement moves the cursor to the end of its interval", async ({ page }) => {
    await openReplay(page);
    const entries = page.locator("ol li button");
    await expect(entries.first()).toBeVisible();
    const target = entries.nth(3);
    await target.click();
    await expect(target).toHaveAttribute("aria-current", "true");
  });
});

test.describe("signal lab", () => {
  test("lists evidence-backed signals with definitions and filters by type", async ({ page }) => {
    await page.goto("/signals");
    await expect(page.getByRole("heading", { name: "Signal Lab" })).toBeVisible();
    await expect(page.getByText("Synthetic data: not real odds.")).toBeVisible();
    await expect(page.getByText(/not betting advice/).first()).toBeVisible();
    const rows = page.locator("tbody tr");
    expect(await rows.count()).toBeGreaterThan(5);
    await expect(page.getByRole("heading", { name: /Definitions/ })).toBeVisible();

    await page.getByLabel("Signal type").selectOption("line_move");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page).toHaveURL(/type=line_move/);
    const badges = page.locator("[data-signal-type]");
    await expect(badges.first()).toBeVisible();
    for (const t of await badges.evaluateAll((els) =>
      els.map((e) => e.getAttribute("data-signal-type")),
    )) {
      expect(t).toBe("line_move");
    }
  });

  test("a signal's replay link opens the replay at the signal's moment", async ({ page }) => {
    await page.goto("/signals?type=line_move");
    const link = page.getByRole("link", { name: "Replay →" }).first();
    const href = await link.getAttribute("href");
    const at = new URL(href!, "http://x").searchParams.get("at")!;
    await link.click();
    await expect(page.getByRole("heading", { name: /Market replay/ })).toBeVisible();
    // The cursor starts on the snapshot at (or just before) the signal time, not "latest".
    const expected = new Intl.DateTimeFormat("en-US", {
      timeZone: ZONE,
      weekday: "short",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(new Date(at));
    await expect(page.getByTestId("replay-time")).toHaveText(expected);
  });

  test("game pages show recent signals", async ({ page }) => {
    await page.goto("/nfl");
    await page
      .locator("section[aria-labelledby^='evt-']")
      .first()
      .getByRole("link")
      .first()
      .click();
    await expect(page.getByRole("heading", { name: "Recent signals" })).toBeVisible();
    await expect(page.getByRole("link", { name: /All signals for this game/ })).toBeVisible();
  });
});

test.describe("data coverage", () => {
  test("shows live collection health and per-book coverage for every seeded game", async ({
    page,
  }) => {
    await page.goto("/data");
    await expect(page.getByRole("heading", { name: "Data Coverage" })).toBeVisible();
    await expect(page.getByText("Synthetic data: not real odds.")).toBeVisible();
    await expect(page.locator("[data-status='ok']")).toBeVisible();

    const table = page.getByRole("table", { name: /Pregame spread coverage/ });
    // Three upcoming games and the finished one.
    await expect(table.locator("tbody tr")).toHaveCount(4);
    await expect(table.getByRole("columnheader", { name: /Pinnacle/ })).toBeVisible();
    // Coverage is text, not color alone: every cell is a percentage or an em dash.
    const cells = await table.locator("tbody td span").allInnerTexts();
    expect(cells.length).toBeGreaterThan(0);
    for (const c of cells) expect(c).toMatch(/^(\d{1,3}%|min|—)$/);

    // Live coverage by time to kickoff: the plan's gap is explained, and markets switch by link.
    const books = page.getByRole("table", { name: /per book and time to kickoff/ });
    await expect(books.getByRole("row", { name: /Caesars/ })).toContainText(
      "Not in these snapshots",
    );
    await expect(books.getByRole("row", { name: /DraftKings/ })).toContainText("%");
    await page.getByRole("navigation", { name: "Market" }).getByRole("link").nth(1).click();
    await expect(page).toHaveURL(/market=/);

    await table.getByRole("link", { name: "Replay →" }).first().click();
    await expect(page.getByRole("heading", { name: /Market replay/ })).toBeVisible();
  });
});

test.describe("research", () => {
  test("lists the pre-registered studies with their status", async ({ page }) => {
    await openSection(page, "Research");
    await expect(page.getByRole("heading", { name: "Research", level: 1 })).toBeVisible();
    await expect(page.locator("article[aria-labelledby^='study-']")).toHaveCount(64);
    // MS-073 (Addendum Y): a slope card judged against 1, not 0.
    await expect(
      page.getByRole("article", { name: /Y1 Favorite–longshot bias at the close/ }),
    ).toContainText("0.947 to 1.118");
    await expect(page.getByText(/^64 pre-registered studies/)).toBeVisible();
    // MS-077 (Addendum AB): the champion lens, descriptive.
    await expect(
      page.getByRole("article", { name: /MS-077 Do the ratings find the champion/ }),
    ).toContainText("−0.57 to +0.15");
    // Phase 16's model and player studies (MS-063–068).
    await expect(
      page.getByRole("article", { name: /MS-068 The model against the line/ }),
    ).toContainText("+0.16 to +0.58");
    const s1 = page.getByRole("article", { name: /S1 Who moves first/ });
    await expect(s1).toContainText("Confirmation · weeks 7–14, held out");
    await expect(s1).toContainText("no claim");
    await expect(s1).toContainText("then withdrawn after the retest");
    await expect(s1.getByRole("link", { name: "Retest report" })).toHaveAttribute(
      "href",
      /late-feed\.md$/,
    );
    await expect(page.getByRole("link", { name: "pre-registered" }).first()).toHaveAttribute(
      "href",
      /PREREGISTRATION\.md$/,
    );
    await expect(page.getByRole("article", { name: /R2 Injury news/ })).toContainText(
      "waiting for data",
    );
  });
});

test.describe("systems", () => {
  test("shows the Wong-teaser backtest, labeled hypothetical", async ({ page }) => {
    await openSection(page, "Research", "Systems");
    await expect(page.getByRole("heading", { name: "Systems", level: 1 })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Wong teasers/ })).toBeVisible();
    await expect(page.getByText("hypothetical", { exact: true }).first()).toBeVisible();
    await expect(page.getByRole("table", { name: /Leg win rate/ })).toContainText("V0");
    await expect(page.locator("figure .recharts-line").first()).toBeVisible();
    await expect(page.getByRole("table", { name: "System catalog results" })).toContainText("F10");
    // MS-103: every strategy is described, F10 with what it learned.
    const f10 = page.locator("#guide-F10");
    await expect(f10).toContainText("logistic regression");
    await expect(f10.getByRole("listitem")).toHaveCount(5);
  });
});

test.describe("system factory", () => {
  test("shows the funnel, filters the systems and explains one", async ({ page }) => {
    await openSection(page, "Portfolio");
    await expect(page.getByRole("heading", { name: "Portfolio", level: 1 })).toBeVisible();
    await expect(page.getByText("Synthetic results: not real.")).toBeVisible();
    await expect(page.getByRole("table", { name: /From rules to candidates/ })).toContainText(
      "Control group",
    );
    // The owner sees the games that fit the one system on a paper trial (MS-144).
    await expect(page.getByRole("heading", { name: "This week", level: 2 })).toBeVisible();
    const week = page.locator("section[aria-labelledby='this-week']");
    await expect(week.getByRole("listitem")).toHaveCount(1);
    await expect(week).toContainText("under 44.5");
    await expect(week).toContainText("not yet confirmed");

    const systems = page.getByRole("table", { name: /Best systems/ });
    await expect(systems.getByRole("row")).toHaveCount(51); // a page of 50, and the header
    await page.getByRole("link", { name: "Next page" }).click();
    await expect(page).toHaveURL(/page=2/);
    await page.getByLabel("Kind").selectOption("movement");
    await page.getByLabel("Contains").fill("unchanged");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page).toHaveURL(/family=movement/);
    await expect(page).not.toHaveURL(/page=2/);
    await expect(systems.getByRole("row").nth(1)).toContainText("unchanged for a day");
    await systems.getByRole("link").first().click();
    await expect(page.getByRole("heading", { name: "The rule", level: 2 })).toBeVisible();
    await expect(page.getByRole("table", { name: "Record by period" })).toContainText("60");
  });
});

test.describe("paper portfolio", () => {
  test("charts synthetic positions, filters by source and strategy", async ({ page }) => {
    await openSection(page, "Portfolio", "Benchmarks");
    await expect(page.getByRole("heading", { name: "Benchmarks", level: 1 })).toBeVisible();
    await expect(page.getByText("Synthetic positions: not real odds or results.")).toBeVisible();
    await expect(page.locator("figure").first().locator(".recharts-line").first()).toBeVisible();
    const table = page.getByRole("table", { name: "Paper results by strategy" });
    await expect(table).toContainText("Wong V0");
    // MS-072: hypothetical sizing and the bootstrap range; nothing is sized below level 4.
    await expect(
      page.getByRole("heading", { name: "Sizing and luck (hypothetical)" }),
    ).toBeVisible();
    const sizing = page.getByRole("table", { name: /Hypothetical sizing/ });
    await expect(sizing).toContainText("Wong V0");
    // The synthetic season is too short to resample (unit tests cover the bootstrap and its fan).
    await expect(
      page.getByText(/No strategy has enough settled weeks to resample yet/),
    ).toBeVisible();
    // MS-104: the owner sees what the systems pick this week.
    await expect(page.getByRole("heading", { name: "This week", level: 2 })).toBeVisible();
    // MS-102: a teaser is one ticket with two legs, at a price the reader picks.
    const tickets = page.getByRole("table", { name: /Teaser tickets/ });
    await expect(tickets.getByRole("cell", { name: /→/ }).first()).toBeVisible();
    await page
      .getByRole("navigation", { name: "Teaser price" })
      .getByRole("link", { name: "−135" })
      .click();
    await expect(page).toHaveURL(/teaser=-135/);
    await expect(page.getByRole("table", { name: /teaser prices by book/ })).toContainText(
      "DraftKings",
    );
    await table.getByRole("link", { name: /F1 Home underdogs/ }).click();
    await expect(page).toHaveURL(/strategy=F1/);
    await expect(
      page.getByRole("heading", { name: "F1 Home underdogs", exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("heading", { name: /Positions: F1 Home underdogs/ })).toBeVisible();
    await page
      .getByRole("navigation", { name: "Position source" })
      .getByRole("link", { name: "Live" })
      .click();
    await expect(page).toHaveURL(/mode=live/);
    await expect(page.getByText("No paper positions yet.")).toBeVisible();
  });
});

test.describe("paper portfolio as a member", () => {
  test.use({ storageState: MEMBER_STORAGE_STATE });
  test("never shows this week's picks (ADR-108)", async ({ page }) => {
    await page.goto("/portfolio");
    await expect(page.getByRole("table", { name: /Best systems/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: "This week" })).toHaveCount(0);
    await page.goto("/portfolio/benchmarks");
    await expect(page.getByRole("table", { name: "Paper results by strategy" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "This week" })).toHaveCount(0);
  });
});

test.describe("ml lab", () => {
  test("lists the experiments with their verdicts", async ({ page }) => {
    await openSection(page, "Research", "ML Lab");
    await expect(page.getByRole("heading", { name: "ML Lab", level: 1 })).toBeVisible();
    await expect(page.locator("article[aria-labelledby^='exp-']")).toHaveCount(4);
    await expect(page.getByRole("article", { name: /MS-036b/ })).toContainText("worse");
    await expect(page.getByRole("table", { name: "Largest model coefficients" })).toBeVisible();
  });
});

test.describe("methods", () => {
  test("the calculator works only on typed numbers", async ({ page }) => {
    await openSection(page, "Research", "Methods");
    await expect(page.getByRole("heading", { name: "Methods", level: 1 })).toBeVisible();
    await expect(page.getByText("Educational calculator, not advice.")).toBeVisible();
    // The note's −125/+105 example: a 4.34% margin.
    await expect(page.getByText(/a margin of 4\.34%/)).toBeVisible();
    await page.getByLabel("Side 2").fill("+100");
    await expect(page.getByText(/a margin of 5\.56%/)).toBeVisible();
    await page.getByLabel("Side 2").fill("abc");
    await expect(page.getByText(/Prices are American odds/)).toBeVisible();
    // Kelly at 55% on −110 less a 3-point error: nothing.
    const kelly = page.getByRole("table", { name: "Kelly fractions of bankroll" });
    await expect(kelly.getByRole("row", { name: /Quarter Kelly/ })).toContainText("0.00%");
    await page.getByLabel("Edge per unit (%)").fill("5");
    await expect(page.getByText(/About 1,968 independent/)).toBeVisible();
  });
});

test("links don't load their pages until they are clicked", async ({ page }) => {
  // Prefetching every visible link made one page view hundreds of requests (ADR-110).
  const prefetched: string[] = [];
  page.on("request", (r) => {
    if (r.headers()["next-router-prefetch"]) prefetched.push(new URL(r.url()).pathname);
  });
  for (const path of ["/players", "/ratings"]) {
    await page.goto(path, { waitUntil: "networkidle" });
    await page.mouse.wheel(0, 2000);
    await page.waitForLoadState("networkidle");
  }
  expect(prefetched).toEqual([]);
});
