import { expect, test } from "@playwright/test";

test("portfolio at another price, then log and remove a real bet", async ({ page }) => {
  await page.goto("/portfolio/benchmarks");
  const shopping = page.getByRole("table", { name: /Units by book price/ });
  await expect(shopping).toContainText("Best price, any book");
  await page.getByLabel("Show results at").selectOption("fanduel");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/price=fanduel/);
  await expect(page.getByText("Showing: FanDuel.")).toBeVisible();
  await expect(page.getByRole("table", { name: /^Open/ })).toContainText("FanDuel");
  await page.getByRole("link", { name: "Back to recorded" }).click();
  await expect(page).not.toHaveURL(/price=/);

  await page.getByRole("link", { name: "My real bets" }).click();
  await expect(page.getByRole("heading", { name: "My Bets", level: 1 })).toBeVisible();
  await page.getByRole("combobox", { name: "Game" }).selectOption({ index: 1 });
  await page.getByLabel("Odds").fill("-110");
  await page.getByLabel("Stake ($)").fill("25");
  await page.getByRole("button", { name: "Save bet" }).click();
  await expect(page.getByText(/Not saved. Spreads and totals need a line/)).toBeVisible();

  await page.getByRole("combobox", { name: "Game" }).selectOption({ index: 1 });
  await page.getByLabel(/^Line/).fill("+3.5");
  await page.getByLabel("Odds").fill("-110");
  await page.getByLabel("Stake ($)").fill("25");
  await page.getByRole("button", { name: "Save bet" }).click();
  await expect(page.getByText("✓ Saved")).toBeVisible();
  const bets = page.getByRole("table", { name: /Every logged bet/ });
  await expect(bets).toContainText("+3.5");
  await expect(bets).toContainText("$25.00");

  await bets.locator("summary").click();
  await bets.getByRole("button", { name: "Remove for good" }).click();
  await expect(page.getByText("No bets logged yet.")).toBeVisible();
});
