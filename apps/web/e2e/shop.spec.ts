import { expect, test } from "@playwright/test";

test("line shop: best prices by exact line, then only my books", async ({ page }) => {
  await page.goto("/shop");
  await expect(page.getByRole("heading", { name: "Line Shop" })).toBeVisible();
  await expect(page.getByText("Synthetic data: not real odds.")).toBeVisible();
  const games = page.getByRole("table", { name: /Best prices for/ });
  await expect(games.first()).toContainText("FanDuel");
  await expect(games.first()).toContainText("%");

  // Register one book only, then shop at just that one.
  await page.getByRole("link", { name: "Edit my books" }).click();
  await expect(page.getByRole("heading", { name: "My books" })).toBeVisible();
  await page.getByLabel(/^FanDuel/).selectOption("not_interested");
  await page.getByRole("button", { name: "Save my books" }).click();
  await expect(page.getByText("✓ Saved")).toBeVisible();
  await page.goto("/account");
  await expect(page.getByLabel(/^FanDuel/)).toHaveValue("not_interested");
  await expect(page.getByLabel(/^DraftKings/)).toHaveValue("registered");

  await page.goto("/shop");
  await page.getByRole("link", { name: "My books", exact: true }).click();
  await expect(page).toHaveURL(/set=mine/);
  await expect(games.first()).toContainText("DraftKings");
  await expect(games.first()).not.toContainText("FanDuel");
  await expect(page.getByRole("checkbox", { name: "FanDuel" })).not.toBeChecked();

  // The checkboxes are the filter: uncheck one more and it goes too.
  await page.getByRole("checkbox", { name: "DraftKings" }).uncheck();
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/set=custom/);
  await expect(games.first()).not.toContainText("DraftKings");
});
