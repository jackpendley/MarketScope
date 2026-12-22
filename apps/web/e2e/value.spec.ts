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
  await expect(page.getByText("Evidence so far: unproven.")).toBeVisible();

  // The demo's Pinnacle prices one home spread 15 cents dearer than DraftKings.
  const found = page.getByRole("table", { name: "Prices better than fair" });
  await expect(found.getByRole("row").nth(1)).toContainText(/\+\d+\.\d%/);
  await expect(found.getByRole("row").nth(1)).toContainText("of bankroll");

  // Pinnacle is a reference, never a book to choose.
  await expect(page.getByRole("checkbox", { name: "Pinnacle" })).toHaveCount(0);
  await page.goto("/nfl?view=value&days=14&set=custom&books=kalshi");
  await expect(page.getByText("Nothing to compare.")).toBeVisible();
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

    for (const path of ["/portfolio/bonuses", "/portfolio/bets"]) {
      await page.goto(path);
      await expect(page.getByText(/could not be found/)).toBeVisible();
    }
  });
});
