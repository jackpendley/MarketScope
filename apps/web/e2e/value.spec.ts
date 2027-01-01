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
  await expect(page.getByText(/A gap to Pinnacle is not proven value/)).toBeVisible();

  // The demo's Pinnacle prices one home spread 15 cents dearer than DraftKings.
  const found = page.getByRole("table", { name: "Prices better than Pinnacle's" });
  await expect(found.getByRole("row").nth(1)).toContainText(/\+\d+\.\d%/);

  // Pinnacle is a reference, never a book to choose.
  await expect(page.getByRole("checkbox", { name: "Pinnacle" })).toHaveCount(0);
  await page.goto("/nfl?view=value&days=14&set=custom&books=kalshi");
  await expect(page.getByText("Nothing to compare.")).toBeVisible();
});

test("the owner sees what prices are worth first, and says whether the app still had one", async ({
  page,
}) => {
  await page.goto("/nfl?view=value");
  const top = page.getByRole("region", { name: /^Worth more than they cost/ });
  await expect(top.getByText(/live checker|every 5 minutes/)).toBeVisible();
  const table = top.getByRole("table", { name: "Prices worth more than they cost" });
  const first = table.getByRole("row").nth(1);
  // The best price is at a book the owner isn't registered with; the same side at BetMGM makes it proven.
  await expect(first).toContainText("+103 theScore Bet (no account)");
  await expect(first).toContainText("Pinnacle has +3");
  await expect(first).toContainText("Also +100 BetMGM");
  await expect(first).toContainText("+4.8%");
  await expect(first).not.toContainText("Not proven yet");
  await expect(table.getByRole("row").last()).toContainText("+104 Bally Bet");
  await expect(table.getByRole("row").last()).toContainText("Not proven yet");
  // At +102 with a 50% chance, 2.1% is gone at about −102.
  const price = table.getByRole("row").filter({ hasText: "+102 DraftKings" }).first();
  await expect(price).toContainText("+2.1%");
  await expect(price).toContainText("-102");
  await price.getByRole("button", { name: "Gone" }).click();
  await expect(price.getByRole("button", { name: "Gone" })).toHaveAttribute("aria-pressed", "true");
  await expect(
    top.getByText(/2 alerts sent so far\. At the close, 1 averaged \+1\.2%/),
  ).toBeVisible();
  await top.getByText(/Earlier in the last day/).click();
  await expect(top.getByText("Lasted 7m: the book moved")).toBeVisible();
  await top.getByText(/How we know/).click();
  await expect(top.getByText(/It passed its test/)).toBeVisible();

  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Price alerts" })).toBeVisible();
});

test("the owner sees crossed prices, marked not proven, with no size", async ({ page }) => {
  await page.goto("/nfl?view=value");
  const crossed = page.getByRole("region", { name: /^Crossed with Pinnacle \(3\) Not proven yet/ });
  const table = crossed.getByRole("table", { name: "Prices crossed with Pinnacle" });
  await expect(table.getByRole("row")).toHaveCount(4);
  const first = table.getByRole("row").nth(1);
  await expect(first).toContainText("Synthetic ReceiverOver 4.5 receptions");
  await expect(first).toContainText("+110 DraftKings");
  await expect(first).toContainText(/Read (just now|\d+m ago)/);
  await expect(first).toContainText(/1h( \d+m)? ago/);
  await expect(first).toContainText("Under -102Caesars, +1.9% on both");
  await expect(table.getByRole("row").nth(2)).toContainText(/\+7\.5.*-150 Hard Rock Bet/);
  await expect(table.getByRole("row").nth(3)).toContainText("Anytime touchdown");
  // One was gone at the newest check, and the feed read the other over 20 minutes ago.
  await expect(crossed.getByText(/Synthetic (Gone|Stale)/)).toHaveCount(0);
  await expect(crossed.getByRole("columnheader", { name: /size/i })).toHaveCount(0);
  await crossed.getByText(/What this is/).click();
  await expect(crossed.getByText(/It gets one test/)).toBeVisible();
});

test("a bankroll adds a bet size to each price, and clearing it takes them away", async ({
  page,
}, info) => {
  test.skip(info.project.name !== "desktop", "one account: the two projects would fight over it");
  const field = page.getByLabel("Bankroll in dollars");
  const save = page.getByRole("button", { name: "Save bankroll" });
  await page.goto("/account");
  await field.fill("lots");
  await save.click();
  await expect(page.getByText("Not saved. Enter dollars, such as 10,000.")).toBeVisible();
  await field.fill("10000");
  await save.click();
  await expect(page.getByText("✓ Saved")).toBeVisible();
  await expect(field).toHaveValue("10,000");

  await page.goto("/nfl?view=value");
  const top = page.getByRole("region", { name: /^Worth more than they cost/ });
  await expect(top.getByRole("columnheader", { name: "Bet size" })).toBeVisible();
  // 3.4% at +120 is 1.4% of the bankroll, shared with the spread on the same game.
  await expect(top.getByRole("row").filter({ hasText: "Dolphins to win" })).toContainText(/\$\d+/);

  await page.goto("/account");
  await field.fill("");
  await save.click();
  await expect(page.getByText("✓ Saved")).toBeVisible();
  await page.goto("/nfl?view=value");
  await expect(top.getByRole("link", { name: "Set your bankroll" })).toBeVisible();
  await expect(top.getByRole("columnheader", { name: "Bet size" })).toHaveCount(0);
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
    await expect(page.getByText("Better than Pinnacle")).toHaveCount(0);
    await expect(page.getByText("Worth more than they cost")).toHaveCount(0);
    await expect(page.getByText("Crossed with Pinnacle")).toHaveCount(0);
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
