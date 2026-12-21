import { expect, test } from "@playwright/test";
import { SYNTHETIC_SEASON } from "./synthetic-season";

// The e2e database holds SYNTHETIC ratings (model_version "synthetic-demo", see
// apps/collector/src/synthetic-ratings.ts): eight teams, weekly snapshots 0-3, plus a finished
// prior season (weeks 0-22).
test.describe("ratings", () => {
  test("shows the KenPom table with a synthetic banner and labeled model estimates", async ({
    page,
  }) => {
    await page.goto("/ratings");
    await expect(page.getByRole("heading", { name: "MarketScope Ratings" })).toBeVisible();
    await expect(
      page.getByText("Synthetic ratings: demo data, not real model output."),
    ).toBeVisible();
    await expect(page.getByText("model estimate", { exact: false }).first()).toBeVisible();
    const rows = page.getByRole("table").locator("tbody tr");
    await expect(rows).toHaveCount(8);
    await expect(rows.first()).toContainText("Buffalo Bills"); // synthetic AdjEM #1 after week 3
    await expect(page.getByText(/Updated [A-Z][a-z]{2} \d+, /)).toBeVisible(); // when rebuilt (ADR-084)
  });

  test("sorts by a column and filters by conference through the URL", async ({ page }) => {
    await page.goto("/ratings");
    await page.getByRole("columnheader", { name: "AdjPace" }).getByRole("link").click();
    await expect(page).toHaveURL(/sort=adjPace/);
    await expect(page.getByRole("table").locator("tbody tr").first()).toContainText(
      "Dallas Cowboys",
    ); // AdjPace #1
    await page.goto("/ratings?conf=NFC");
    await expect(page.getByRole("table").locator("tbody tr")).toHaveCount(2);
  });

  test("the week selector shows an earlier snapshot", async ({ page }) => {
    await page.goto("/ratings");
    await page.getByLabel("Ratings after").selectOption({ label: "Preseason" });
    await page.getByRole("button", { name: "Show" }).click();
    await expect(page).toHaveURL(/week=0/);
    await expect(page.getByText(/· Preseason ·/)).toBeVisible();
  });

  test("switching the season offers that season's weeks and opens its final snapshot", async ({
    page,
  }) => {
    await page.goto("/ratings");
    const week = page.getByLabel("Ratings after");
    await expect(week.locator("option")).toHaveCount(4); // the current season: preseason to week 3
    await page.locator("select[name=season]").selectOption(String(SYNTHETIC_SEASON - 1));
    await expect(page).toHaveURL(new RegExp(`season=${SYNTHETIC_SEASON - 1}&week=22`));
    await expect(week.locator("option")).toHaveCount(23);
    await expect(week.locator("option").last()).toHaveText("Super Bowl");
    await expect(week).toHaveValue("22");
    await expect(page.getByText(/· Super Bowl ·/)).toBeVisible();
    // Choosing a week navigates by itself, and keeps the season.
    await week.selectOption({ label: "Wild Card" });
    await expect(page).toHaveURL(new RegExp(`season=${SYNTHETIC_SEASON - 1}&week=19`));
  });

  test("a finished season marks its champion and every playoff exit; the current one doesn't", async ({
    page,
  }) => {
    await page.goto(`/ratings?season=${SYNTHETIC_SEASON - 1}`);
    await expect(page.getByRole("columnheader", { name: "Playoffs" })).toBeVisible();
    await expect(page.getByText(/Super Bowl champion\./)).toBeVisible();
    const phi = page.getByRole("row").filter({ hasText: "Philadelphia Eagles" });
    await expect(phi).toContainText("★ Champion");
    await expect(page.getByRole("row").filter({ hasText: "Kansas City Chiefs" })).toContainText(
      "Lost SB",
    );
    // Hindsight on every week of a finished season, including the preseason table.
    await page.goto(`/ratings?season=${SYNTHETIC_SEASON - 1}&week=0`);
    await expect(phi).toContainText("★ Champion");
    // The team page names the result; the current season shows none.
    await page.goto(`/teams/PHI?season=${SYNTHETIC_SEASON - 1}`);
    await expect(page.getByText(/result: Won the Super Bowl/)).toBeVisible();
    await page.goto("/ratings");
    await expect(page.getByRole("columnheader", { name: "Playoffs" })).toHaveCount(0);
    await expect(page.getByText("★ Champion")).toHaveCount(0);
  });

  test("without JavaScript a changed season drops the old season's week", async ({ page }) => {
    // What the plain form submits: the current season's week 3 with the season switched.
    await page.goto(`/ratings?from=${SYNTHETIC_SEASON}&season=${SYNTHETIC_SEASON - 1}&week=3`);
    await expect(page.getByText(/· Super Bowl ·/)).toBeVisible();
  });

  test("a team page shows ratings, the trend, Five Factors, schedule estimates and staff", async ({
    page,
  }) => {
    await page.goto("/ratings");
    await page.getByRole("link", { name: "Kansas City Chiefs" }).click();
    await expect(page.getByRole("heading", { name: /Kansas City Chiefs/ })).toBeVisible();
    await expect(page.getByRole("img", { name: /AdjEM by week/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Five Factors/ })).toBeVisible();
    const schedule = page.locator("section[aria-labelledby='schedule'] tbody tr");
    await expect(schedule).toHaveCount(4);
    await expect(schedule.last()).toContainText("%"); // the upcoming game's model estimate
    await expect(page.getByText("Synthetic Coach 1")).toBeVisible();
  });

  test("unknown teams return the not-found page", async ({ page }) => {
    const res = await page.goto("/teams/XYZ");
    expect(res?.status()).toBe(404);
  });
});

test("the ratings API returns the latest snapshot in the standard envelope", async ({
  request,
}) => {
  const res = await request.get("/api/ratings");
  expect(res.ok()).toBe(true);
  const body = await res.json();
  expect(body.meta).toMatchObject({ count: 8, modelVersion: "synthetic-demo", week: 3 });
  expect(body.data[0]).toMatchObject({ team: "BUF", adjEmRank: 1 });
});

test.describe("season projections", () => {
  test("the projections page groups teams by division with labeled simulated odds", async ({
    page,
  }) => {
    await page.goto("/projections");
    await expect(page.getByRole("heading", { name: "Season projections" })).toBeVisible();
    await expect(
      page.getByText("Synthetic projections: demo data, not real model output."),
    ).toBeVisible();
    await expect(page.getByText("model estimate", { exact: false }).first()).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(3); // AFC East, AFC West, NFC East
    const west = page.getByRole("table", { name: "AFC West" });
    await expect(west.locator("tbody tr")).toHaveCount(4);
    await expect(page.getByText(/Updated [A-Z][a-z]{2} \d+, /)).toBeVisible();
    await page.goto("/projections?conf=NFC");
    await expect(page.getByRole("table")).toHaveCount(1);
  });

  test("a team page shows its season outlook and win distribution", async ({ page }) => {
    await page.goto("/teams/BUF");
    await expect(page.getByRole("heading", { name: /Season outlook/ })).toBeVisible();
    await expect(page.getByRole("img", { name: /simulated regular-season wins/ })).toBeVisible();
    await expect(page.getByRole("img", { name: /Playoff odds by week/ })).toBeVisible();
  });

  test("the projections API returns the latest week", async ({ request }) => {
    const res = await request.get("/api/projections");
    expect(res.ok()).toBe(true);
    const body = await res.json();
    expect(body.meta).toMatchObject({
      count: 8,
      modelVersion: "synthetic-demo",
      week: 3,
      sims: 10000,
    });
    expect(body.data[0].winDist).toHaveLength(18);
  });
});
