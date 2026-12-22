import { expect, test } from "@playwright/test";
import { E2E_MEMBER } from "./e2e-user";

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

test.describe("a member who isn't the owner", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("sees no link to the value finder, and its address shows nothing", async ({ page }) => {
    await page.goto("/login?next=/nfl");
    await page.getByLabel("Username or email").fill(E2E_MEMBER.username);
    await page.getByLabel("Password", { exact: true }).fill(E2E_MEMBER.password!);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("heading", { name: "NFL Odds Board" })).toBeVisible();
    const views = page.getByRole("navigation", { name: "Odds sections" });
    await expect(views.getByRole("link", { name: "Best price" })).toBeVisible();
    await expect(views.getByRole("link", { name: "Value finder" })).toHaveCount(0);

    await page.goto("/nfl?view=value");
    await expect(page.getByText(/could not be found/)).toBeVisible();
    await expect(page.getByText("Better than fair")).toHaveCount(0);
    await expect(page.getByText("of bankroll")).toHaveCount(0);
  });
});
