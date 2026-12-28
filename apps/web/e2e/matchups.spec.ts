import { expect, test } from "@playwright/test";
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
    await expect(page.getByText("64% to play")).toBeVisible();
  });

  test("a card lists significant absences and links to the matchup's injuries", async ({
    page,
  }) => {
    await page.goto("/matchups");
    const card = page.getByRole("article", { name: "LV at LAC" });
    await expect(card.getByText("Significant absences")).toBeVisible();
    await expect(
      card.getByText(
        "QB Synthetic QB LV (Questionable, 64% to start) · T Synthetic Tackle LV · CB Synthetic Corner LV",
      ),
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
    const lv = page.getByRole("region", { name: /Las Vegas Raiders significant absences/ });
    await expect(lv).toContainText("Synthetic QB LV (Questionable, 64% to start)");
    await expect(lv).toContainText("QB effect −0.8 pts");
    await expect(lv).toContainText("Missed 2 games; eligible after 2 more games");
    await expect(lv).toContainText("2 starters out");
    // Most valuable first, with what each is worth and ESPN's attributed estimate.
    await expect(lv.getByRole("listitem").first()).toContainText("Synthetic Tackle LV");
    await expect(lv).toContainText("worth 0.7 pts when he plays");
    await expect(lv).toContainText(/ESPN: Injured Reserve, estimated return Dec 27/);
    await expect(lv).toContainText("Sleeper's depth chart has Synthetic Backup LV at QB1");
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
    await expect(page.getByText(/move the model estimate 1\.9 points toward LAC/)).toBeVisible();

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
