import { expect, test } from "@playwright/test";
import { SYNTHETIC_SEASON } from "./synthetic-season";

// Player value pages against the synthetic seed (apps/collector/src/synthetic-players.ts): made-up players, two per
// position on each synthetic team; BUF's first player leads every board.

test.describe("player value", () => {
  test("ranks a position's forecast values and links to the player", async ({ page }) => {
    await page.goto("/nfl");
    await page
      .getByRole("navigation", { name: "Primary" })
      .getByRole("link", { name: "Players" })
      .click();
    await expect(page.getByRole("heading", { name: "Player value", level: 1 })).toBeVisible();
    const table = page.getByRole("table");
    await expect(table.getByRole("row").nth(1)).toContainText("Synthetic BUF QB 1");
    await expect(page.getByText(/CC-BY-SA 4.0/).first()).toBeVisible();
    await table.getByRole("link", { name: "Synthetic BUF QB 1" }).click();
    await expect(page.getByRole("heading", { name: "Synthetic BUF QB 1", level: 1 })).toBeVisible();
    await expect(
      page.getByText(`points per game above replacement, ${SYNTHETIC_SEASON}`),
    ).toBeVisible();
    const seasons = page.getByRole("table", { name: "Season value by season" });
    await expect(seasons.getByRole("row")).toHaveCount(3); // header + two seasons
  });

  test("season values show WAR and every position has a board", async ({ page }) => {
    await page.goto(`/players?kind=season&group=OL&season=${SYNTHETIC_SEASON - 1}`);
    await expect(page.getByRole("columnheader", { name: "WAR" })).toBeVisible();
    await expect(page.getByRole("table").getByRole("row").nth(1)).toContainText(
      "Synthetic BUF OL 1",
    );
    await expect(page.getByRole("link", { name: "Defensive backs" })).toBeVisible();
  });

  test("team pages list their players by value", async ({ page }) => {
    await page.goto("/teams/KC");
    const section = page.getByRole("region", { name: `Players by value, ${SYNTHETIC_SEASON}` });
    await expect(section).toContainText("Synthetic KC QB 1");
  });

  test("an unknown player is a 404", async ({ page }) => {
    const res = await page.goto("/players/00-0000000");
    expect(res?.status()).toBe(404);
  });
});
