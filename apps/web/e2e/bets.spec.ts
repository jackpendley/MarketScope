import { expect, test } from "@playwright/test";
import { createDb } from "@marketscope/db";
import { staysPut } from "./stays-put";
import { expectTablesFit, FONTS, setFont } from "./table-check";

// Both tests write to the one account's bet log.
test.describe.configure({ mode: "serial" });

/** An empty log before each test, and after the last: a failed test must not leave its bet to others. */
async function emptyBetLog() {
  const { sql, close } = createDb(
    process.env.E2E_DATABASE_URL ?? "postgres://localhost:5432/marketscope_e2e_test",
    { max: 1 },
  );
  await sql`DELETE FROM user_bets`;
  await close();
}
test.beforeEach(emptyBetLog);
test.afterAll(emptyBetLog);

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
  // Not the first game: value.spec.ts, which may run at the same time, expects no bets on that one.
  await page.getByRole("combobox", { name: "Game" }).selectOption({ index: 2 });
  await page.getByLabel("Odds").fill("-110");
  await page.getByLabel("Stake ($)").fill("25");
  await page.getByRole("button", { name: "Save bet" }).click();
  await expect(page.getByText(/Not saved. Spreads, totals and props need a line/)).toBeVisible();

  await page.getByRole("combobox", { name: "Game" }).selectOption({ index: 2 });
  await page.getByLabel(/^Line/).fill("+3.5");
  await page.getByLabel("Odds").fill("-110");
  await page.getByLabel("Stake ($)").fill("25");
  await page.getByLabel(/^Most the book allowed/).fill("40");
  await page.getByRole("button", { name: "Save bet" }).click();
  await expect(page.getByText("✓ Saved")).toBeVisible();
  const bets = page.getByRole("table", { name: /Every logged bet/ });
  await expect(bets).toContainText("+3.5");
  await expect(bets).toContainText("$25.00");
  await expect(bets).toContainText("$40.00");

  await bets.locator("summary").click();
  await bets.getByRole("button", { name: "Remove for good" }).click();
  await expect(page.getByText("No bets logged yet.")).toBeVisible();
});

test("log a player prop and type in how it ended", async ({ page }) => {
  await page.goto("/portfolio/bets");
  const started = page.locator('optgroup[label="Started or finished"] option').first();
  await page
    .getByRole("combobox", { name: "Game" })
    .selectOption(await started.getAttribute("value"));
  await page.getByRole("combobox", { name: "Bet" }).selectOption("prop:over");
  await page.getByLabel(/^Line/).fill("4.5");
  await page.getByLabel("Odds").fill("+105");
  await page.getByLabel("Stake ($)").fill("10");
  await page.getByLabel("Player (props only)").fill("Synthetic Player");
  await page.getByLabel("Prop counts").selectOption("receptions");
  await page.getByRole("button", { name: "Save bet" }).click();
  const bets = page.getByRole("table", { name: /Every logged bet/ });
  await expect(bets).toContainText("Synthetic Player over 4.5 receptions");
  await bets.getByRole("combobox", { name: /^Result of Synthetic Player/ }).selectOption("win");
  await page.setViewportSize({ width: 1400, height: 420 });
  const save = bets.getByRole("button", { name: "Save" });
  await staysPut(page, save, () => save.click(), /\/portfolio\/bets$/);
  await expect(bets).toContainText("+$10.50");
  // Again from open to won in the wider font, where a longer profit once pushed the row onto more lines.
  const result = bets.getByRole("combobox", { name: /^Result of Synthetic Player/ });
  await setFont(page, FONTS.wide);
  await result.selectOption("");
  await save.click();
  await expect(bets).not.toContainText("+$10.50");
  await result.selectOption("win");
  await staysPut(page, save, () => save.click(), /\/portfolio\/bets$/);
  await expect(bets).toContainText("+$10.50");
  await setFont(page, FONTS.default);
  await expectTablesFit(page, "the bet log"); // opens "Remove" too
  await bets.getByRole("button", { name: "Remove for good" }).click();
  await expect(page.getByText("No bets logged yet.")).toBeVisible();
});
