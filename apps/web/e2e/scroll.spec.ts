import { expect, test } from "@playwright/test";
import { staysPut } from "./stays-put";
import { SYNTHETIC_SEASON } from "./synthetic-season";

// Changing a filter, a sort or a view keeps the reader where they were (ADR-163). A short window, so
// that even the small synthetic tables have somewhere to scroll.
test.use({ viewport: { width: 1400, height: 420 } });

test("ratings: sorting, the conference filter and the season", async ({ page }) => {
  await page.goto("/ratings");
  const pace = page.getByRole("columnheader", { name: "AdjPace" }).getByRole("link");
  await staysPut(page, pace, () => pace.click(), /sort=adjPace/);
  await expect(page.getByRole("table").locator("tbody tr").first()).toContainText("Dallas Cowboys");

  const conference = page.getByRole("combobox", { name: "Conference" });
  await conference.selectOption("AFC");
  const show = page.getByRole("button", { name: "Show" });
  await staysPut(page, conference, () => show.click(), /conf=AFC/);
  await expect(page).toHaveURL(/sort=adjPace/);
  await expect(page.getByRole("table").locator("tbody tr")).toHaveCount(6);

  const season = page.locator("select[name=season]");
  await staysPut(
    page,
    season,
    () => season.selectOption(String(SYNTHETIC_SEASON - 1)),
    new RegExp(`season=${SYNTHETIC_SEASON - 1}`),
  );

  // The page isn't rebuilt, so the fields must follow the back button.
  await page.goBack();
  await expect(season).toHaveValue(String(SYNTHETIC_SEASON));
  await page.goBack();
  await expect(conference).toHaveValue("");
});

test("a sort doesn't scroll along with a row that moves", async ({ page }) => {
  await page.goto("/ratings");
  const rows = page.getByRole("table").locator("tbody tr");
  for (const [column, param] of [
    ["AdjPace", "adjPace"],
    ["AdjEM", null],
  ] as const) {
    // From partway down the rows, where Chrome would hold on to the row at the top of the window.
    await rows.nth(4).evaluate((el) => el.scrollIntoView({ block: "start" }));
    const before = await page.evaluate(() => window.scrollY);
    const order = await rows.allInnerTexts();
    // The header is out of sight, so not a Playwright click, which would scroll to it.
    await page
      .getByRole("columnheader", { name: column, exact: true })
      .getByRole("link")
      .evaluate((a: HTMLAnchorElement) => a.click());
    await expect(page).toHaveURL(param ? new RegExp(`sort=${param}`) : /^(?!.*sort=)/);
    await expect.poll(() => rows.allInnerTexts()).not.toEqual(order);
    await page.waitForTimeout(300);
    expect(await page.evaluate(() => window.scrollY)).toBe(before);
  }
});

test("odds: the filters, the book presets and Reset, which clears unsent changes", async ({
  page,
}) => {
  await page.goto("/nfl?view=price&days=14");
  const apply = page.getByRole("button", { name: "Apply" });
  await page.getByRole("combobox", { name: "Market" }).selectOption("spreads");
  await staysPut(page, apply, () => apply.click(), /market=spreads/);

  const team = page.getByRole("searchbox", { name: "Team" });
  await team.fill("never sent");
  const reset = page.getByRole("link", { name: "Reset" });
  await staysPut(page, reset, () => reset.click(), /\/nfl\?view=price$/);
  await expect(team).toHaveValue("");
  await expect(page.getByRole("combobox", { name: "Market" })).toHaveValue("");
});

test("other filter forms: projections, matchups, signals, replay history and portfolio", async ({
  page,
}) => {
  const show = page.getByRole("button", { name: /^(Show|Apply)$/ });
  await page.goto("/projections");
  await page.getByRole("combobox", { name: "Conference" }).selectOption("AFC");
  await staysPut(page, show, () => show.click(), /conf=AFC/);

  await page.goto("/matchups");
  const week = page.getByRole("combobox", { name: "Week" });
  await staysPut(page, week, () => week.selectOption({ index: 0 }), /week=/);

  await page.goto("/signals");
  await page.getByRole("combobox", { name: "Detected within" }).selectOption("30d");
  await staysPut(page, show, () => show.click(), /window=30d/);

  await page.goto("/replay");
  await page.getByRole("link", { name: "Replay →", exact: true }).first().click();
  await page.getByRole("combobox", { name: "Range" }).selectOption({ index: 0 });
  await staysPut(page, show, () => show.click(), /range=/);

  await page.goto("/portfolio");
  await page.getByRole("combobox", { name: "Market" }).selectOption("totals");
  await staysPut(page, show, () => show.click(), /market=totals/);
  const clear = page.getByRole("link", { name: "Clear" });
  await staysPut(page, clear, () => clear.click(), /\/portfolio$/);
  await expect(page.getByRole("combobox", { name: "Market" })).toHaveValue("");

  await page.goto("/portfolio/benchmarks");
  await page.getByLabel("Show results at").selectOption("fanduel");
  await staysPut(page, show, () => show.click(), /price=fanduel/);
  const strategy = page.locator("main table a[href*='strategy=']").first();
  await staysPut(page, strategy, () => strategy.click(), /strategy=/);
});

test("views chosen by a link: player positions and data coverage", async ({ page }) => {
  await page.goto("/players");
  const position = page
    .getByRole("navigation", { name: "Position" })
    .getByRole("link", { name: /^(WR|Receivers|Wide receivers)/ })
    .first();
  await staysPut(page, position, () => position.click(), /group=/);

  await page.goto("/data");
  const totals = page
    .getByRole("navigation", { name: "Market" })
    .getByRole("link", { name: "Total" });
  await staysPut(page, totals, () => totals.click(), /market=totals/);
});

test("another page, another section and the current tab still open at the top", async ({
  page,
}) => {
  const scrollY = () => page.evaluate(() => window.scrollY);
  await page.goto("/ratings");
  await page.getByRole("link", { name: "Kansas City Chiefs" }).click();
  await expect(page.getByRole("heading", { name: /Kansas City Chiefs/ })).toBeVisible();
  await expect.poll(scrollY).toBeLessThan(200);

  await page.goto("/nfl?days=14");
  await page.evaluate(() => {
    window.scrollTo(0, 600);
    // The tabs are out of sight here, as they would be for a keyboard user.
    [...document.querySelectorAll<HTMLAnchorElement>("nav[aria-label='Odds sections'] a")]
      .find((a) => a.textContent === "Best price")!
      .click();
  });
  await expect(page.getByRole("heading", { name: "Best Price", level: 1 })).toBeVisible();
  await expect.poll(scrollY).toBeLessThan(200);
});
