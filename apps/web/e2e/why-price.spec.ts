import { expect, test } from "@playwright/test";
import { FINISHED_GAME, gameHref } from "./pages";
import { expectTablesFit } from "./table-check";

// MS-175: how Pinnacle moved, beside a game's prices. The seed copies Pinnacle and Circa from DraftKings.

test("an upcoming game shows Pinnacle's move as context, without Circa", async ({ page }) => {
  await page.goto(await gameHref(page));
  const panel = page.getByRole("region", { name: "Why this price" });
  await expect(panel.locator("tbody tr")).toHaveCount(3);
  await expect(panel).toContainText("the first price we saw");
  await expect(panel).toContainText(
    "was worth −3.2% against its last price before kickoff, no better than the other side",
  );
  await expect(panel).toContainText("Circa's prices reach us only after a game");
  await expect(panel.locator("tbody")).not.toContainText("Circa");
  // The other books are counted, and those without a price are named rather than called unmoved.
  await expect(panel).toContainText(/No price at the last look: .*Fanatics/);
  await expect(panel).not.toContainText(
    /\b(picks?|locks?|bets?|betting|edge|sharp money|recommend)\b/i,
  );
});

test("a finished game follows it to kickoff, with Circa", async ({ page }) => {
  await page.goto(FINISHED_GAME);
  const panel = page.getByRole("region", { name: "Why this price" });
  await expect(panel.locator("tbody tr")).toHaveCount(3);
  await expect(panel).toContainText("up to kickoff");
  // The seed's Circa is a copy of the same prices, so it moved whenever Pinnacle did.
  for (const row of await panel.locator("tbody tr").all())
    await expect(row).toContainText(/Circa: (same way|didn't move)/);
});

test("the panel's table fits at every width", async ({ page }) => {
  test.setTimeout(120_000);
  for (const path of [await gameHref(page), FINISHED_GAME]) {
    await page.goto(path);
    const panel = page.getByRole("region", { name: "Why this price" });
    await expect(panel).toBeVisible();
    await expectTablesFit(page, path);
    // The widest values a real game gives.
    await panel.locator("tbody tr").evaluateAll((rows) => {
      const put = (row: Element, label: string, texts: string[]) => {
        const cell = row.querySelector(`td[data-label^="${label}"]`)!;
        cell.innerHTML = texts
          .map((t, i) => (i === 0 ? t : `<span class="block text-xs text-muted">${t}</span>`))
          .join("");
      };
      for (const row of rows) {
        put(row, "Moved toward", ["Commanders", "+12.4 points"]);
        put(row, "Pinnacle", ["−10.5, price only"]);
        put(row, "Did it hold", ["Switched sides", "This side since", "Nov 28, 12:58 AM MST"]);
        put(row, "Other books", [
          "5 of 9 followed",
          "Circa: other way",
          "Haven't followed: DraftKings, Hard Rock, BetRivers",
          "No price at the last look: theScore",
        ]);
      }
    });
    await expectTablesFit(page, path);
  }
});

test("screenshots of the panel", async ({ page }) => {
  const dir = process.env.WHY_SHOTS;
  test.skip(!dir, "set WHY_SHOTS to a folder");
  for (const [name, path] of [
    ["upcoming", await gameHref(page)],
    ["finished", FINISHED_GAME],
  ] as const) {
    await page.goto(path);
    const panel = page.getByRole("region", { name: "Why this price" });
    for (const width of [1400, 768, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      await panel.screenshot({ path: `${dir}/${name}-${width}.png` });
    }
  }
});
