import { expect, test } from "@playwright/test";

test("turn a bonus bet into a fixed profit, from our prices or typed ones", async ({ page }) => {
  await page.goto("/portfolio/bets");
  await page.getByRole("link", { name: "Boost and bonus finder" }).click();
  await expect(
    page.getByRole("heading", { name: "Boost and Bonus Finder", level: 1 }),
  ).toBeVisible();

  await page.getByRole("textbox", { name: "Amount ($)" }).fill("200");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page).toHaveURL(/amount=200/);
  const best = page
    .getByRole("table", { name: "Ways to use the offer, most profit first" })
    .getByRole("row")
    .nth(1);
  await expect(best).toContainText("DraftKings");
  await expect(best).toContainText(/\$\d+\.\d\d/);

  // A book without live prices: $200 at +300, hedged at −400, is $480 on the other side for $120.
  await page.getByRole("textbox", { name: "Offer's price (optional)" }).fill("+300");
  await page.getByRole("textbox", { name: "Other side's price" }).fill("-400");
  await page.getByRole("button", { name: "Calculate" }).click();
  const typed = page.getByRole("region", { name: "With your prices" });
  await expect(typed).toContainText("$480.00");
  await expect(typed).toContainText("$120.00");

  await page.getByRole("textbox", { name: "Amount ($)" }).fill("lots");
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByText(/Amount: dollars/)).toBeVisible();
});
