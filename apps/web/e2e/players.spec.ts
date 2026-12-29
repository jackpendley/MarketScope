import { openSection } from "./nav";
import { expect, test } from "@playwright/test";
import { SYNTHETIC_SEASON } from "./synthetic-season";

// Player value pages against the synthetic seed (apps/collector/src/synthetic-players.ts): made-up players, two per
// position on each synthetic team; BUF's first player leads every board.

test.describe("player value", () => {
  test("ranks a position's season values and links to the player", async ({ page }) => {
    await openSection(page, "Ratings", "Players");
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
    await expect(seasons.getByRole("row")).toHaveCount(4); // header + this season to date + two seasons
    await expect(seasons).toContainText("Passing and routes");
  });

  test("season values show WAR and every position has a board", async ({ page }) => {
    await page.goto(`/players?kind=season&group=OL&season=${SYNTHETIC_SEASON - 1}`);
    await expect(page.getByRole("columnheader", { name: "WAR" })).toBeVisible();
    await expect(page.getByRole("table").getByRole("row").nth(1)).toContainText(
      "Synthetic BUF OL 1",
    );
    await expect(page.getByRole("link", { name: "Defensive backs" })).toBeVisible();
  });

  test("current values show expected plays", async ({ page }) => {
    await page.goto("/players?kind=current&group=WR");
    await expect(
      page.getByRole("columnheader", { name: "Expected plays next game" }),
    ).toBeVisible();
    await expect(page.getByRole("table").getByRole("row").nth(1)).toContainText(
      "Synthetic BUF WR 1",
    );
  });

  test("team pages list their players by value", async ({ page }) => {
    await page.goto("/teams/KC");
    const section = page.getByRole("region", { name: `Players by value, ${SYNTHETIC_SEASON}` });
    await expect(section).toContainText("Synthetic KC QB 1");
  });

  test("a player's season stats show the average, his rank and the season before", async ({
    page,
  }) => {
    await page.goto("/players/SYN-BUF-RB-1");
    const section = page.getByRole("region", { name: `Advanced stats, ${SYNTHETIC_SEASON}` });
    await expect(section).toContainText("Context, not a forecast");
    const table = section.getByRole("table", { name: `Rushing stats, ${SYNTHETIC_SEASON}` });
    await expect(table.getByRole("row")).toHaveCount(9); // header + eight stats
    await expect(table.getByRole("row").nth(1)).toContainText("1st of");
  });

  test("the stats page sorts, filters and links to the player", async ({ page }) => {
    await openSection(page, "Ratings", "Player stats");
    await expect(page.getByRole("heading", { name: "Player stats", level: 1 })).toBeVisible();
    const table = page.getByRole("table", { name: `Receiving stats, ${SYNTHETIC_SEASON}` });
    const first = table.getByRole("row").nth(1);
    await expect(first).toContainText("Synthetic BUF");
    const column = table.getByRole("columnheader", { name: "Yds/route" });
    await expect(column).toHaveAttribute("aria-sort", "descending");
    await column.getByRole("link").click();
    await expect(column).toHaveAttribute("aria-sort", "ascending");
    await expect(first).not.toContainText("Synthetic BUF");

    await page.goto(`/players/stats?role=rushing&season=${SYNTHETIC_SEASON - 1}&min=100`);
    const rushing = page.getByRole("table", { name: `Rushing stats, ${SYNTHETIC_SEASON - 1}` });
    await expect(rushing).toContainText("Synthetic BUF RB 1");
    await expect(rushing).not.toContainText("Synthetic BUF RB 2"); // 60 carries
    await rushing.getByRole("link", { name: "Synthetic BUF RB 1" }).click();
    await expect(page.getByRole("heading", { name: "Synthetic BUF RB 1", level: 1 })).toBeVisible();
  });

  test("an unknown player is a 404", async ({ page }) => {
    const res = await page.goto("/players/00-0000000");
    expect(res?.status()).toBe(404);
  });
});
