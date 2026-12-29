import { expect, test } from "@playwright/test";
import { MEMBER_STORAGE_STATE } from "./e2e-user";

test("the owner finds prices better than fair, filtered like the other odds views", async ({
  page,
}) => {
  await page.goto("/nfl?view=price&days=14");
  const views = page.getByRole("navigation", { name: "Odds sections" });
  await views.getByRole("link", { name: "Value finder" }).click();
  await expect(page.getByRole("heading", { name: "Value Finder", level: 1 })).toBeVisible();
  await expect(page).toHaveURL("/nfl?view=value&days=14");
  await expect(views.getByRole("link", { name: "Value finder" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByText("Prices from 1%: this rule failed its test.")).toBeVisible();

  // The demo's Pinnacle prices one home spread 15 cents dearer than DraftKings.
  const found = page.getByRole("table", { name: "Prices better than fair" });
  await expect(found.getByRole("row").nth(1)).toContainText(/\+\d+\.\d%/);
  // The rule failed its test, so no stake is shown (ADR-136).
  await expect(page.getByText("of bankroll")).toHaveCount(0);

  // Pinnacle is a reference, never a book to choose.
  await expect(page.getByRole("checkbox", { name: "Pinnacle" })).toHaveCount(0);
  await page.goto("/nfl?view=value&days=14&set=custom&books=kalshi");
  await expect(page.getByText("Nothing to compare.")).toBeVisible();
});

test("the owner sees 3% prices first, by kind, with their age and no stake", async ({ page }) => {
  await page.goto("/nfl?view=value");
  const top = page.getByRole("region", { name: /^3% and up/ });
  const table = top.getByRole("table", { name: "Prices 3% or more better than fair" });
  const strong = table.getByRole("row").nth(1);
  await expect(strong).toContainText("+120 BetMGM");
  await expect(strong).toContainText("+3.4%");
  await expect(strong).toContainText("20m");
  await expect(strong).toContainText("Strongest kind");
  await expect(table.getByRole("row").nth(2)).toContainText("Different line, Early");
  await expect(table.getByRole("row").nth(2)).toContainText("Pinnacle has +3");
  await expect(table.getByText("DraftKings")).toHaveCount(0); // 2.1% stays below
  await top.getByText(/Exploratory and unproven/).click();
  await expect(top.getByText(/"not proven" is the likely answer/)).toBeVisible();
});

test("the owner sees live prices and says whether the app still had one", async ({ page }) => {
  await page.goto("/nfl?view=value");
  const live = page.getByRole("region", { name: "Live prices" });
  await expect(live.getByText(/live checker|checked every 5 minutes/)).toBeVisible();
  const price = live.getByRole("row").filter({ hasText: "+102 DraftKings" }).first();
  await expect(price).toContainText("+2.1%");
  await price.getByRole("button", { name: "Gone" }).click();
  await expect(price.getByRole("button", { name: "Gone" })).toHaveAttribute("aria-pressed", "true");
  await live.getByText(/Earlier in the last day/).click();
  await expect(live.getByText("Lasted 7m: the book moved")).toBeVisible();

  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Price alerts" })).toBeVisible();
});

test("a phone can fetch the Home Screen files without signing in", async ({
  playwright,
  baseURL,
}) => {
  const anonymous = await playwright.request.newContext({
    baseURL,
    storageState: { cookies: [], origins: [] },
  });
  for (const [path, type] of [
    ["/manifest.webmanifest", /manifest/],
    ["/sw.js", /javascript/],
    ["/icon-192.png", /png/],
  ] as const) {
    const res = await anonymous.get(path, { maxRedirects: 0 });
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toMatch(type);
  }
  // Near misses still need an account.
  expect((await anonymous.get("/sw.js/nfl", { maxRedirects: 0 })).status()).toBe(307);
  await anonymous.dispose();
});

test("the owner's brief on a game page gathers value, movement, model and weather", async ({
  page,
}) => {
  await page.goto("/nfl");
  await page.locator("section[aria-labelledby^='evt-']").first().getByRole("link").first().click();
  const brief = page.getByRole("region", { name: "Your brief" });
  await expect(brief).toContainText("DraftKings");
  await expect(brief).toContainText(/Total \d/);
  await expect(brief).toContainText("Not the opening line");
  await expect(brief).toContainText("Weather");
  await expect(brief).toContainText("None logged.");
});

test("the boost finder ranks a boost hedged and unhedged, and values a boosted price", async ({
  page,
}) => {
  await page.goto("/portfolio/bonuses?type=boost&boost=50&amount=25");
  await expect(page.getByRole("heading", { name: "Boost and Bonus Finder" })).toBeVisible();
  const alone = page.getByRole("table", { name: /no hedge/ });
  await expect(alone.getByRole("row").nth(1)).toContainText("%");
  await page.goto("/portfolio/bonuses?type=boost&boost=50&amount=25&minOdds=50");
  await expect(page.getByText(/Minimum odds: American odds/)).toBeVisible();

  await page.goto("/portfolio/bonuses");
  await page.locator("select[name=type]").selectOption("special");
  await page.getByLabel("Offer's price (optional)").fill("+150");
  await page.getByLabel("Other side's price").fill("-120");
  await page.getByLabel("Price before the boost").fill("+100");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByText(/Not hedged: an average of/)).toContainText("if it wins 48% of");
});

test.describe("a member who isn't the owner", () => {
  test.use({ storageState: MEMBER_STORAGE_STATE });

  test("sees no link to the value finder, and personal pages show nothing", async ({ page }) => {
    await page.goto("/nfl");
    await expect(page.getByRole("heading", { name: "NFL Odds Board" })).toBeVisible();
    const views = page.getByRole("navigation", { name: "Odds sections" });
    await expect(views.getByRole("link", { name: "Best price" })).toBeVisible();
    await expect(views.getByRole("link", { name: "Value finder" })).toHaveCount(0);

    await page.goto("/nfl?view=value");
    await expect(page.getByText(/could not be found/)).toBeVisible();
    await expect(page.getByText("Better than fair")).toHaveCount(0);
    await expect(page.getByText("3% and up")).toHaveCount(0);
    await expect(page.getByText("Live prices")).toHaveCount(0);
    await expect(page.getByText("of bankroll")).toHaveCount(0);

    await page.goto("/nfl");
    await page
      .locator("section[aria-labelledby^='evt-']")
      .first()
      .getByRole("link")
      .first()
      .click();
    await expect(page.getByRole("heading", { name: "Feed coverage" })).toBeVisible();
    await expect(page.getByText("Your brief")).toHaveCount(0);

    await page.goto("/account");
    await expect(page.getByRole("heading", { name: "Change password" })).toBeVisible();
    await expect(page.getByText("Price alerts")).toHaveCount(0);

    for (const path of ["/portfolio/bonuses", "/portfolio/bets"]) {
      await page.goto(path);
      await expect(page.getByText(/could not be found/)).toBeVisible();
    }
  });
});
