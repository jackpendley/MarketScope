import { expect, test } from "@playwright/test";
import { MEMBER_STORAGE_STATE } from "./e2e-user";
import { syntheticGameId } from "./synthetic-season";

// The e2e database holds SYNTHETIC games, ratings and estimates (model_version "synthetic-demo",
// apps/collector/src/synthetic-ratings.ts): weeks 1-3 final, week 4 upcoming. Week 4's MIA@BUF and
// PHI@DAL link to the synthetic odds events of the same teams.
test.describe("matchups and model scorecard", () => {
  test("the matchups page shows the upcoming week's labeled model estimates", async ({ page }) => {
    await page.goto("/matchups");
    await expect(page.getByRole("heading", { name: "Matchups" })).toBeVisible();
    await expect(
      page.getByText("Synthetic estimates: demo data, not real model output."),
    ).toBeVisible();
    await expect(page.getByText("model estimate", { exact: false }).first()).toBeVisible();
    const cards = page.locator("article");
    await expect(cards).toHaveCount(4);

    const buf = page.getByRole("article", { name: "MIA at BUF" });
    await expect(buf.getByText("Consensus now")).toBeVisible();
    await expect(buf.getByText(/^BUF −\d/)).toBeVisible(); // board consensus, posted sign
    await expect(buf.getByRole("table", { name: /contributions, BUF vs MIA/ })).toBeVisible();
    await expect(buf.getByText("Synthetic QB BUF")).toBeVisible();
  });

  test("a card lists significant absences and links to the matchup's injuries", async ({
    page,
  }) => {
    await page.goto("/matchups");
    const card = page.getByRole("article", { name: "LV at LAC" });
    await expect(card.getByText("Significant absences")).toBeVisible();
    // The quarterback in doubt has his own line, never a place among the absences.
    await expect(
      card.getByText("T Synthetic Tackle LV · CB Synthetic Corner LV", { exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("article", { name: "MIA at BUF" })).toContainText(
      "No injury breakdown stored for this game.",
    );
    await card.getByRole("link", { name: "Injuries →" }).click();
    await expect(page).toHaveURL(
      new RegExp(`/matchups/${syntheticGameId(4, "LV", "LAC")}/injuries$`),
    );

    await expect(page.getByRole("heading", { name: /^Injuries: .* at .*/ })).toBeVisible();
    await expect(
      page.getByText("Synthetic injuries: demo data, not real players or model output."),
    ).toBeVisible();
    const lvQb = page.getByRole("region", { name: "Las Vegas Raiders quarterback" });
    await expect(lvQb).toContainText("Synthetic QB LV is questionable");
    await expect(lvQb).toContainText("worth −0.8 points of LV's margin");
    const lv = page.getByRole("region", { name: /Las Vegas Raiders significant absences/ });
    await expect(lv).not.toContainText("Synthetic QB LV");
    await expect(lv).toContainText("Missed 2 games; eligible after 2 more games");
    await expect(lv).toContainText("2 starters out");
    // Most valuable first, with what each is worth and ESPN's attributed estimate.
    await expect(lv.getByRole("listitem").first()).toContainText("Synthetic Tackle LV");
    await expect(lv).toContainText("worth 0.7 pts when he plays");
    await expect(lv).toContainText(/ESPN: Injured Reserve, estimated return Dec 27/);
    const since = page.getByRole("region", { name: "Las Vegas Raiders news since the estimate" });
    await expect(since).toContainText("Synthetic Linebacker LV");
    await expect(since).toContainText("Out");
    await expect(
      page.getByRole("region", { name: "Los Angeles Chargers news since the estimate" }),
    ).toContainText("Nothing new.");
    await expect(
      page.getByRole("region", { name: /Los Angeles Chargers significant absences/ }),
    ).toContainText("No regular starter missing.");
    // LAC: QB +0.3, receiver -0.2; LV: QB -0.8, tackle -0.67, corner -0.28. Net 0.1 + 1.75 = 1.85.
    await expect(
      page.getByText(/move the stored model estimate 1\.9 points toward LAC/),
    ).toBeVisible();

    const report = page.getByRole("region", { name: "Las Vegas Raiders injury report" });
    const tackle = report.getByRole("row", { name: /Synthetic Tackle LV/ });
    await expect(tackle).toContainText("Out");
    await expect(tackle).toContainText("98%");
    await expect(tackle).toContainText("−0.7 pts");
    await expect(report.getByRole("row", { name: /Synthetic Backup LV/ })).toContainText(
      "(alternate)",
    );
    await expect(report.getByRole("row", { name: /Synthetic Corner LV/ })).toContainText(
      "ESPN est.",
    );
    await expect(page.getByText(/must miss at least four games, then be designated/)).toBeVisible();
  });

  test("a starter in doubt gets both results", async ({ page }) => {
    await page.goto("/matchups");
    const card = page.getByRole("article", { name: "LV at LAC" });
    const line = card.getByTestId("qb-LV");
    await expect(line).toContainText("Synthetic QB LV is questionable (injury report).");
    await expect(line).toContainText(
      "Likely starter if he sits: Synthetic Backup LV (next on the depth chart).",
    );
    await expect(line).toContainText("The stored estimate gives Synthetic QB LV 64% to start.");
    // The stored LAC by 7.0 used 0.64 x 0.05 + 0.36 x -0.10 = -0.004: -1.1 points with him, +1.9 without.
    await expect(line).toContainText(
      /Model estimate if Synthetic QB LV: LAC by 5\.9, LV \d+% to win/,
    );
    await expect(line).toContainText(
      /Model estimate if Synthetic Backup LV: LAC by 8\.9, LV \d+% to win/,
    );
    await expect(card.getByText("weighing both quarterbacks").first()).toBeVisible();
    await expect(card.getByText(/LV 19\.0 – LAC 26\.0/)).toBeVisible(); // the stored score still leads
    await expect(card.getByTestId("qb-LAC")).toHaveText("LAC Synthetic QB LAC");
  });

  test("a starter ESPN has ruled out: the replacement's result leads, and the stored one stays", async ({
    page,
  }) => {
    await page.goto("/matchups");
    const card = page.getByRole("article", { name: "PHI at DAL" });
    // Stored: PHI by 4.0. The backup is 0.25 worse, 20 points a unit: DAL by 1.0, on the same total.
    await expect(card.getByText("with PHI", { exact: true }).first()).toBeVisible();
    await expect(card.getByText("PHI 22.0 – DAL 23.0")).toBeVisible();
    const line = card.getByTestId("qb-PHI");
    await expect(line).toContainText(/Synthetic QB PHI is out \(Synthetic ankle; ESPN, \w+ \d+, /);
    await expect(line).toContainText(
      "Likely starter: Synthetic Backup PHI (started the last game).",
    );
    await expect(line).toContainText("Model estimate if Synthetic Backup PHI: DAL by 1.0");
    await expect(card.getByTestId("stored-estimate")).toContainText(
      "Stored estimate, made with Synthetic QB PHI: PHI by 4.0",
    );
    await expect(card.getByText(/Model estimate: PHI by 4\.0/)).toBeVisible(); // the bars add up to it
    await expect(card).toContainText("None."); // he isn't among the absences

    await card.getByRole("link", { name: /Odds and line history/ }).click();
    const panel = page.getByRole("region", { name: "Model estimate" });
    await expect(panel.getByText("DAL by 1.0", { exact: true })).toBeVisible();
    await expect(panel.getByTestId("qb-PHI")).toContainText("Synthetic QB PHI is out");
    await expect(panel.getByTestId("stored-estimate")).toContainText("PHI by 4.0");
    // The owner's brief says the same.
    const brief = page.getByRole("region", { name: "Your brief" });
    await expect(brief).toContainText("DAL by 1.0");
    await expect(brief).toContainText("PHI Synthetic QB PHI is out");

    await page.goto(`/matchups/${syntheticGameId(4, "PHI", "DAL")}/injuries`);
    const phi = page.getByRole("region", { name: "Philadelphia Eagles quarterback" });
    await expect(phi).toContainText("Model estimate if Synthetic Backup PHI: DAL by 1.0");
    await expect(page.getByTestId("stored-estimate")).toContainText(
      "The stored estimate was made with Synthetic QB PHI: PHI by 4.0",
    );
    const report = page.getByRole("region", { name: "Philadelphia Eagles injury report" });
    const row = report.getByRole("row", { name: /Synthetic QB PHI/ });
    await expect(row).toContainText("(used by the estimate)");
    await expect(row).toContainText("ESPN: Out");
  });

  test("a matchup without a breakdown says so, and an unknown game is a 404", async ({ page }) => {
    await page.goto(`/matchups/${syntheticGameId(4, "MIA", "BUF")}/injuries`);
    await expect(page.getByText("No injury breakdown stored for this game.")).toBeVisible();
    const res = await page.goto("/matchups/1999_01_XXX_YYY/injuries");
    expect(res?.status()).toBe(404);
  });

  test("an earlier week shows finals against the estimate and the close", async ({ page }) => {
    await page.goto("/matchups");
    await page.getByLabel("Week").selectOption({ label: "Week 1" });
    await page.getByRole("button", { name: "Show" }).click();
    await expect(page).toHaveURL(/week=1/);
    await expect(page.getByText("Close (nflverse)").first()).toBeVisible();
    await expect(page.getByText(/missed by \d/).first()).toBeVisible();
  });

  test("the game page shows the model panel next to the consensus", async ({ page }) => {
    await page.goto("/matchups");
    await page
      .getByRole("article", { name: "MIA at BUF" })
      .getByRole("link", { name: /Odds and line history/ })
      .click();
    await expect(page.getByRole("heading", { name: "Model estimate" })).toBeVisible();
    await expect(
      page.getByText("Synthetic estimate: demo data, not real model output."),
    ).toBeVisible();
    await expect(page.getByRole("table", { name: /contributions, BUF vs MIA/ })).toBeVisible();
    await expect(page.getByRole("link", { name: /Week 4 matchups/ })).toBeVisible();
  });

  test("the game page lists both teams' key players, the away team first", async ({ page }) => {
    await page.goto("/matchups");
    await page
      .getByRole("article", { name: "MIA at BUF" })
      .getByRole("link", { name: /Odds and line history/ })
      .click();
    const rushing = page.getByRole("table", { name: "Rushing stats by player" });
    await expect(rushing.getByRole("row")).toHaveCount(5); // header + two rushers a team
    await expect(rushing.getByRole("row").nth(1)).toContainText("Synthetic MIA RB 1");
    await expect(rushing.getByRole("row").nth(3)).toContainText("Synthetic BUF RB 1");
    await expect(page.getByText(/a listed player may not play/)).toBeVisible();
    await rushing.getByRole("link", { name: "Synthetic BUF RB 1" }).click();
    await expect(page.getByRole("heading", { name: "Synthetic BUF RB 1", level: 1 })).toBeVisible();
  });

  test("the scorecard shows the forward test and the one-time test record", async ({ page }) => {
    await page.goto("/model");
    await expect(page.getByRole("heading", { name: "Model scorecard" })).toBeVisible();
    await expect(
      page.getByText("Synthetic scorecard: demo data, not real model output."),
    ).toBeVisible();
    await expect(page.getByText(/12 games final, 4 awaiting a result/)).toBeVisible();
    const live = page.getByRole("table", { name: "Live forward test vs the close" });
    await expect(live.getByRole("row", { name: /Margin MAE/ })).toContainText("12");
    await expect(
      page.getByRole("table", { name: "Margin error by week" }).locator("tbody tr"),
    ).toHaveCount(3);
    const record = page.getByRole("table", { name: /test record/ });
    await expect(record.locator("tbody tr")).toHaveCount(3);
    await expect(record.locator("tbody tr").first()).toContainText("synthetic-demo");
  });
});

test.describe("a member", () => {
  test.use({ storageState: MEMBER_STORAGE_STATE });

  test("sees the same quarterback lines, and no brief", async ({ page }) => {
    await page.goto("/matchups");
    const card = page.getByRole("article", { name: "PHI at DAL" });
    await expect(card.getByTestId("qb-PHI")).toContainText("Synthetic QB PHI is out");
    await expect(card.getByTestId("stored-estimate")).toContainText("PHI by 4.0");
    await card.getByRole("link", { name: /Odds and line history/ }).click();
    const panel = page.getByRole("region", { name: "Model estimate" });
    await expect(panel.getByTestId("qb-PHI")).toContainText("Synthetic QB PHI is out");
    await expect(page.getByRole("region", { name: "Your brief" })).toHaveCount(0);
  });
});

test("the matchups and model APIs return model estimates in the standard envelope", async ({
  request,
}) => {
  const m = await request.get("/api/matchups");
  expect(m.ok()).toBe(true);
  const body = await m.json();
  expect(body.meta).toMatchObject({ count: 4, modelVersion: "synthetic-demo", week: 4 });
  expect(body.data[0].estimate).toMatchObject({ homeQbP: 1, version: "synthetic-demo" });

  const s = await request.get("/api/model");
  expect(s.ok()).toBe(true);
  const model = await s.json();
  expect(model.data.scorecard.games).toBe(12);
  expect(model.data.pending).toBe(4);
  expect(model.data.runs[0].runKind).toBe("test");
  expect(model.meta.versions).toEqual(["synthetic-demo"]);
  const unknown = await request.get("/api/model?version=ratings-v9");
  expect(unknown.status()).toBe(400);
});
