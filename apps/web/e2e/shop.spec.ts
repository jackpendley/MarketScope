import { expect, test } from "@playwright/test";
import { staysPut } from "./stays-put";

test("Board and Best price are one page: switching keeps the team, market and dates", async ({
  page,
}) => {
  await page.goto("/nfl?q=Packers&market=spreads&days=14&set=custom&books=draftkings");
  const views = page.getByRole("navigation", { name: "Odds sections" });
  await expect(views.getByRole("link", { name: "Board" })).toHaveAttribute("aria-current", "page");
  await views.getByRole("link", { name: "Best price" }).click();
  await expect(page.getByRole("heading", { name: "Best Price", level: 1 })).toBeVisible();
  await expect(page).toHaveURL("/nfl?view=price&q=Packers&market=spreads&days=14");
  await expect(page.getByRole("table", { name: /Best prices for/ })).toHaveCount(1);
  // The books differ between the views, so they start from every book again.
  await expect(page.getByRole("checkbox", { name: "Kalshi" })).toBeChecked();
  // By role, not label: just after a click React still holds a hidden copy of the streamed page.
  await page.getByRole("searchbox", { name: "Team" }).fill("");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/view=price/);
  await views.getByRole("link", { name: "Board" }).click();
  await expect(page.getByRole("heading", { name: "NFL Odds Board" })).toBeVisible();
  await expect(page).toHaveURL("/nfl?market=spreads&days=14");
});

test("best prices by exact line, then only my books", async ({ page }) => {
  // The old address still works, with its filters.
  await page.goto("/shop?days=14");
  await expect(page).toHaveURL(/\/nfl\?(?=.*view=price)(?=.*days=14)/);
  await expect(page.getByRole("heading", { name: "Best Price", level: 1 })).toBeVisible();
  await expect(page.getByText("Synthetic data: not real odds.")).toBeVisible();
  const games = page.getByRole("table", { name: /Best prices for/ });
  await expect(games.first()).toContainText("FanDuel");
  await expect(games.first()).toContainText("%");

  // Register one book only, then shop at just that one.
  await page.getByRole("link", { name: "Edit my books" }).click();
  await expect(page.getByRole("heading", { name: "My books" })).toBeVisible();
  await page.getByLabel(/^FanDuel/).selectOption("not_interested");
  await page.setViewportSize({ width: 1400, height: 420 });
  const save = page.getByRole("button", { name: "Save my books" });
  await staysPut(page, save, () => save.click(), /\/account/);
  await page.setViewportSize({ width: 1400, height: 1000 });
  await expect(page.getByText("✓ Saved")).toBeVisible();
  await expect(page.getByLabel(/^FanDuel/)).toHaveValue("not_interested");
  await page.goto("/account");
  await expect(page.getByLabel(/^FanDuel/)).toHaveValue("not_interested");
  await expect(page.getByLabel(/^DraftKings/)).toHaveValue("registered");

  await page.goto("/nfl?view=price");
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
