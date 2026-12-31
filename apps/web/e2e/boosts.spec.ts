import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { createDb } from "@marketscope/db";
import { expectTablesFit } from "./table-check";

// Claude and the odds service are e2e/stub-providers.ts: no request leaves this machine.
test.describe.configure({ mode: "serial" });

/** A picture made in the browser, since the stand-in reads the same offers from any of them. */
async function picture(page: Page) {
  const data = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 1206;
    canvas.height = 2622;
    canvas.getContext("2d")!.fillText("Synthetic", 20, 20);
    return canvas.toDataURL("image/png").split(",")[1]!;
  });
  return { name: "shot.png", mimeType: "image/png", buffer: Buffer.from(data, "base64") };
}

const section = (page: Page) => page.getByRole("region", { name: "Your profit boosts" });
const shot = (page: Page, name: string) =>
  process.env.SHOTS ? section(page).screenshot({ path: `${process.env.SHOTS}/${name}.png` }) : null;

test("screenshots become saved boosts, each with its best bet", async ({ page }) => {
  await page.goto("/portfolio/bonuses");
  const boosts = section(page);
  // A retry starts with what the first try saved.
  const remove = boosts.getByRole("button", { name: /^Remove/ });
  for (let left = await remove.count(); left > 0; left--) {
    await remove.first().click();
    await expect(remove).toHaveCount(left - 1);
  }
  const sizes: number[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST") sizes.push(r.postDataBuffer()?.length ?? 0);
  });
  const shots = [await picture(page), await picture(page)];
  await boosts.getByLabel("Add screenshots").setInputFiles(shots);
  // Both pictures show the same four offers, which are listed once.
  await expect(boosts.getByRole("heading", { name: /4 boosts read/ })).toBeVisible();
  await expect(boosts.getByText("Synthetic Hoops Boost: not for the NFL")).toBeVisible();
  await expect(boosts.getByText("Bets up to $50 (assumed)").first()).toBeVisible();
  await expect(boosts.getByRole("status")).toHaveText("");
  expect(sizes).toHaveLength(2);
  await shot(page, "read-desktop");

  // One picture didn't show the book, so nothing can be saved until it is chosen.
  const save = boosts.getByRole("button", { name: "Save all 4" });
  await expect(save).toBeDisabled();
  await boosts.getByText("Synthetic Cropped Boost").click();
  const cropped = boosts.getByRole("listitem").filter({ hasText: "Synthetic Cropped Boost" });
  await cropped.getByLabel("Book").selectOption("fanduel");
  await cropped.getByRole("button", { name: "Use these values" }).click();
  await save.click();
  await expect(boosts.getByText("✓ Saved")).toBeVisible();

  await boosts.getByRole("button", { name: "Check prices" }).click();
  await expect(boosts.getByText("Checked 5 games for 8 credits.")).toBeVisible();
  const any = boosts.getByRole("table", { name: "Best bet for Synthetic Any Bet Boost" });
  await expect(any.getByRole("row").nth(1)).toContainText(/to win/);
  await expect(any.getByRole("row").nth(1)).toContainText("-145 → -116");
  await expect(any.getByRole("row").nth(1)).toContainText("$50");
  // A parlay boost starts with the live prices; the check's own parlay, touchdowns included, is folded.
  const parlay = boosts.getByRole("table", { name: "Best parlay for Synthetic Parlay Boost" });
  await expect(parlay.getByRole("row").nth(1).getByText(/ @ /)).toHaveCount(3);
  await expect(parlay).toContainText("highest average");
  await boosts.getByText(/With touchdown scorers too, from your last price check/).click();
  const checked = boosts.getByRole("table", { name: "Best bet for Synthetic Parlay Boost" });
  await expect(checked.getByRole("row").nth(1).getByText(/ @ /)).toHaveCount(3);
  await shot(page, "best-desktop");
  const axe = await new AxeBuilder({ page }).include("#main").analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
  await expectTablesFit(page, "saved boosts");
});

test("a value can be corrected, and the same screenshot doesn't undo it or add a copy", async ({
  page,
}) => {
  await page.goto("/portfolio/bonuses");
  const boosts = section(page);
  const card = () =>
    boosts.getByRole("listitem").filter({ hasText: "Synthetic Touchdown Boost" }).first();
  await card().getByText("Bets up to $10").click();
  await card().getByLabel("Largest bet ($)").fill("20");
  await card().getByRole("button", { name: "Use these values" }).click();
  await expect(card().getByText("Bets up to $20")).toBeVisible();

  await boosts.getByLabel("Add screenshots").setInputFiles([await picture(page)]);
  await expect(boosts.getByText("Updates a saved boost")).toHaveCount(3);
  // The picture without a book can't be matched by itself, so it is left out here.
  await boosts
    .getByRole("listitem")
    .filter({ has: page.getByText("New", { exact: true }) })
    .getByRole("button", { name: "Leave out" })
    .click();
  await boosts.getByRole("button", { name: "Save all 3" }).click();
  await expect(boosts.getByText("✓ Saved")).toBeVisible();
  await expect(boosts.getByRole("button", { name: /^Remove/ })).toHaveCount(4);
  await expect(card().getByText("Bets up to $20")).toBeVisible();
});

test("the boosts fit a phone, and one can be removed", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/portfolio/bonuses");
  const boosts = section(page);
  await expect(boosts.getByRole("table").first()).toBeVisible();
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  expect(await fits()).toBe(true);
  await shot(page, "best-phone");
  await boosts
    .getByText(/^The next 4$/)
    .first()
    .click();
  await expect(boosts.getByRole("table", { name: /^Next bets for/ }).first()).toBeVisible();
  await boosts.getByText("Synthetic Any Bet Boost").first().click();
  expect(await fits()).toBe(true);
  await shot(page, "correct-phone");
  await boosts.getByRole("button", { name: "Remove Synthetic Cropped Boost" }).click();
  await expect(boosts.getByRole("button", { name: /^Remove/ })).toHaveCount(3);
});

test("no stake is shown on a price older than 30 minutes", async ({ page }) => {
  await page.goto("/portfolio/bonuses");
  const best = section(page).getByRole("table", { name: "Best bet for Synthetic Any Bet Boost" });
  await expect(best).toContainText("$50");
  const { sql, close } = createDb(
    process.env.E2E_DATABASE_URL ?? "postgres://localhost:5432/marketscope_e2e_test",
    { max: 1 },
  );
  await sql`
    UPDATE boost_price_checks SET prices = (
      SELECT jsonb_agg(leg || jsonb_build_object('pricedAt', now() - interval '31 minutes'))
      FROM jsonb_array_elements(prices) leg
    ) WHERE prices IS NOT NULL`;
  await close();
  await page.reload();
  await expect(section(page).getByText("These prices are over 30 minutes old.")).toBeVisible();
  await expect(best).toContainText("-145 → -116");
  await expect(best).not.toContainText("$");
  await shot(page, "old-prices");
});
