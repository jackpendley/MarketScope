import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { createDb } from "@marketscope/db";
import { expectTablesFit } from "./table-check";

const shot = (page: Page, region: string, name: string) =>
  process.env.SHOTS
    ? page
        .getByRole("region", { name: region })
        .screenshot({ path: `${process.env.SHOTS}/${name}.png` })
    : null;
const fits = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);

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

test("a typed boost shows the best 1 to 4 bets in different games", async ({ page }) => {
  const at = (book: string) => `/portfolio/bonuses?type=boost&book=${book}&amount=25&boost=30`;
  await page.goto(at("draftkings"));
  const region = "As a parlay: the best 1 to 4 bets in different games";
  const parlay = page.getByRole("region", { name: region });
  const best = parlay.getByRole("table", { name: "Best parlay for this offer" });
  await expect(best.getByRole("row").nth(1)).toContainText("$25");
  await expect(best.getByRole("row").nth(1)).toContainText("highest average");
  await expect(parlay).toContainText(/estimates/);
  await expect(parlay.getByText(/Fewer bets/)).toBeVisible();
  await parlay.locator("summary").click();
  const others = parlay.getByRole("table", { name: "Other numbers of bets for this offer" });
  await expect(others.getByRole("row").nth(1)).toContainText("1 bet");
  await expect(parlay.getByText(/Not proven yet/)).toHaveCount(0);
  await shot(page, region, "parlay-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, region, "parlay-phone");
  expect(await fits(page)).toBe(true);
  await expectTablesFit(page, "parlays");

  await page.goto(at("betrivers"));
  await expect(parlay.getByText(/Not proven yet/)).toBeVisible();
});

test("a same-game slip is read, corrected and judged", async ({ page }) => {
  // The seeded players' names differ only by a number, which matching leaves out, so these two are added.
  const { sql, close } = createDb(
    process.env.E2E_DATABASE_URL ?? "postgres://localhost:5432/marketscope_e2e_test",
    { max: 1 },
  );
  await sql`
    INSERT INTO nfl_player_values
      (gsis_id, player_name, position_group, team, season, kind, plays, games, points_per_game, quality_per_play, as_of, model)
    SELECT 'SYN-SLIP-' || p.pos, p.name, p.pos, 'BUF', (SELECT max(season) FROM nfl_player_values), 'season', 1, 1, -9, 0, now(), 'MS-106'
    FROM (VALUES ('QB', 'Synthetic Slip Passer'), ('WR', 'Synthetic Slip Receiver')) p (pos, name)
    ON CONFLICT DO NOTHING`;
  await close();
  await page.goto("/portfolio/bonuses");
  const region = "Same-game slip check";
  const slip = page.getByRole("region", { name: region });
  const png = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 600;
    canvas.getContext("2d")!.fillText("Synthetic", 20, 20);
    return canvas.toDataURL("image/png").split(",")[1]!;
  });
  await slip.getByLabel("Add a slip's screenshot").setInputFiles({
    ...{ name: "slip.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") },
  });
  await expect(slip.getByLabel("Player").first()).toHaveValue("Synthetic Slip Passer");
  await expect(slip.getByLabel("Boosted price")).toHaveValue("+500");
  await expect(slip.getByText(/Costs up to 2 credits/)).toBeVisible();
  const check = slip.getByRole("button", { name: "Check this slip" });
  await check.click();
  await expect(slip.getByText("Good value", { exact: false }).first()).toBeVisible();
  await expect(slip.getByText("50.0% by itself").first()).toBeVisible();
  const axe = await new AxeBuilder({ page }).include("#main").analyze();
  expect(axe.violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
  await shot(page, region, "slip-desktop");

  // Without the boost the same slip isn't worth it, and changing a value drops the old answer.
  await slip.getByLabel("Boosted price").fill("");
  await expect(slip.getByText("Fair price", { exact: true })).toHaveCount(0);
  await check.click();
  await expect(slip.getByText("Not good value")).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, region, "slip-phone");
  expect(await fits(page)).toBe(true);

  // Two touchdown scorers are one of the kinds that failed the check.
  for (const i of [0, 1]) await slip.getByLabel("Kind of bet").nth(i).selectOption("anytime_td");
  await check.click();
  await expect(slip.getByText("Can't judge this slip")).toBeVisible();
  await expect(slip.getByText(/our estimate wasn't good enough/)).toBeVisible();
});

test("a slip can be typed, and says what is missing", async ({ page }) => {
  await page.goto("/portfolio/bonuses");
  const slip = page.getByRole("region", { name: "Same-game slip check" });
  await slip.getByRole("button", { name: "Type it in" }).click();
  await slip.getByRole("button", { name: "Check this slip" }).click();
  await expect(slip.getByRole("alert")).toHaveText("Choose the book.");
  await slip.getByRole("button", { name: "Remove bet 2" }).click();
  await slip.getByLabel("Kind of bet").selectOption("total");
  await expect(slip.getByText("Costs nothing: it uses prices already stored")).toBeVisible();
});
