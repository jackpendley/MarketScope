import { expect, type Page, test } from "@playwright/test";
import { gameHref, PAGES } from "./pages";
import { findTableProblems, FONTS, setFont, WIDTHS } from "./table-check";

// The rules are in table-check.ts. The boost and bet log tests check their own tables, which are empty here.
const groups = [0, 1, 2, 3];
for (const group of groups) {
  test(`no table is cut off and no short value wraps, at any width (${group + 1} of ${groups.length})`, async ({
    page,
  }) => {
    test.setTimeout(180_000);
    const game = await gameHref(page);
    const pages = [...PAGES, game, `${game}/history`].filter((_, i) => i % groups.length === group);
    const problems: string[] = [];
    for (const path of pages) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      problems.push(...(await findTableProblems(page, path)));
    }
    expect(problems).toEqual([]);
  });
}

test.describe("projections", () => {
  /** The widest values a real season produces; the synthetic one is in week 3. */
  const WIDEST = {
    cells: ["10-6-1", "+10.5 12", "12.5 11–14", ">99.9%", ">99.9%", ">99.9%", ">99.9%"],
    team: ["Washington Commanders", "Commanders", "WAS"],
    badge: "★ Champion",
  };

  /** Fills the tables with those values and measures them. */
  const measure = (page: Page) =>
    page.locator("main table").evaluateAll((all, widest) => {
      const texts = (cell: Element) => {
        const parts = cell.querySelectorAll("a span, :scope > span"); // a name has hidden forms
        const range = document.createRange();
        return (parts.length > 0 ? [...parts] : [cell])
          .filter((part) => part.getBoundingClientRect().width > 1)
          .flatMap((part) => {
            range.selectNodeContents(part);
            return [...range.getClientRects()];
          });
      };
      return all.map((table) => {
        for (const row of table.querySelectorAll("tbody tr")) {
          const [name, ...cells] = row.children;
          name!.querySelectorAll("a span").forEach((form, i) => {
            form.textContent = widest.team[i]!;
          });
          const badge = name!.querySelector(":scope > span");
          if (badge) badge.textContent = widest.badge;
          cells.forEach((cell, i) => {
            cell.textContent = widest.cells[i] ?? ">99.9%";
          });
        }
        const box = table.parentElement!.getBoundingClientRect();
        const cells = [...table.querySelectorAll("thead th, tbody td")];
        return {
          name: table.getAttribute("aria-label") ?? table.querySelector("caption")!.textContent!,
          left: box.left,
          top: box.top,
          columns: [...table.querySelectorAll("thead th")].map((th) =>
            Math.round(th.getBoundingClientRect().left - box.left),
          ),
          cut: table.scrollWidth - table.parentElement!.clientWidth,
          tallest: Math.max(
            ...[...table.querySelectorAll("tbody tr")].map((r) => r.getBoundingClientRect().height),
          ),
          spills: cells
            .filter((cell) => {
              const edge = cell.getBoundingClientRect();
              return texts(cell).some((r) => r.right > edge.right + 1 || r.left < edge.left - 1);
            })
            .map((cell) => cell.textContent),
        };
      });
    }, WIDEST);

  /** The current season, and a finished one, whose playoff badges need more room. */
  for (const [season, sideBySide] of [
    ["this", 1536],
    ["a finished", 1680],
  ] as const)
    for (const width of [640, ...WIDTHS.slice(1, 6), 1680, ...WIDTHS.slice(6)]) {
      // Between a phone and an iPad, the badges leave a finished season to scroll beside its teams.
      if (season === "a finished" && width === 640) continue;
      test(`${season} season: one line per row, columns lined up, at ${width} px`, async ({
        page,
      }) => {
        await page.setViewportSize({ width, height: 1000 });
        await page.goto("/projections");
        const first = page.getByRole("table", { name: "NFC East" });
        await expect(first).toBeVisible();
        if (season === "a finished") {
          const team = await first.getByRole("link").first().getAttribute("href");
          await page.goto(`/projections?season=${Number(/season=(\d+)/.exec(team!)![1]) - 1}`);
          await expect(page.getByText("Super Bowl champion.")).toBeVisible();
          await expect(first).toBeVisible();
        }
        for (const [label, font] of Object.entries(FONTS)) {
          await setFont(page, font);
          const tables = await measure(page);
          expect(tables.map((t) => t.name)).toEqual(["AFC East", "AFC West", "NFC East"]);
          for (const t of tables) {
            const where = `${t.name}, ${label} font`;
            expect.soft(t.cut, `${where}: cut off`).toBeLessThanOrEqual(1);
            expect.soft(t.spills, `${where}: runs out of its cell`).toEqual([]);
            expect.soft(t.tallest, `${where}: a row on two lines`).toBeLessThan(34);
            expect.soft(t.columns, `${where}: columns`).toEqual(tables[0]!.columns);
          }
          // One column of divisions, and the two conferences side by side only where both fit whole.
          const [afc, west, nfc] = tables;
          expect(west!.left).toBe(afc!.left);
          expect(west!.top).toBeGreaterThan(afc!.top);
          if (width >= sideBySide) {
            expect(nfc!.left).toBeGreaterThan(afc!.left + 600);
            expect(nfc!.top).toBe(afc!.top);
          } else expect(nfc!.left).toBe(afc!.left);
        }
      });
    }
});
