import { expect, test } from "@playwright/test";
import { gameHref, PAGES } from "./pages";
import { expectTablesFit, WIDTHS } from "./table-check";

// The rules are in table-check.ts. The boost and bet log tests check their own tables, which are empty here.
const groups = [0, 1, 2, 3];
for (const group of groups) {
  test(`no table is cut off and no short value wraps, at any width (${group + 1} of ${groups.length})`, async ({
    page,
  }) => {
    test.setTimeout(180_000);
    const game = await gameHref(page);
    const pages = [...PAGES, game, `${game}/history`].filter((_, i) => i % groups.length === group);
    for (const path of pages) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await expectTablesFit(page, path);
    }
  });
}

test.describe("projections", () => {
  /** The widest values a real season produces; the synthetic one is in week 3. */
  const WIDEST = ["10-6-1", "+10.5 12", "12.5 11–14", ">99.9%", ">99.9%", ">99.9%", ">99.9%"];

  for (const width of [640, ...WIDTHS.slice(1)])
    test(`every row is one line and columns line up at ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 1000 });
      await page.goto("/projections");
      await expect(page.getByRole("table", { name: "NFC East" })).toBeVisible();
      const tables = await page.locator("main table").evaluateAll((all, widest) => {
        const lineOf = (cell: Element) => cell.getBoundingClientRect().height;
        return all.map((table) => {
          for (const row of table.querySelectorAll("tbody tr"))
            [...row.children].slice(1).forEach((cell, i) => {
              cell.textContent = widest[i] ?? ">99.9%";
            });
          const box = table.parentElement!;
          const cells = [...table.querySelectorAll("thead th, tbody td + td")]; // the name has hidden forms
          return {
            name: table.getAttribute("aria-label") ?? table.querySelector("caption")!.textContent!,
            left: box.getBoundingClientRect().left,
            top: box.getBoundingClientRect().top,
            columns: [...table.querySelectorAll("thead th")].map((th) =>
              Math.round(th.getBoundingClientRect().left - box.getBoundingClientRect().left),
            ),
            cut: table.scrollWidth - box.clientWidth,
            tallest: Math.max(...[...table.querySelectorAll("tbody tr")].map(lineOf)),
            spills: cells
              .filter((cell) => {
                const range = document.createRange();
                range.selectNodeContents(cell);
                const edge = cell.getBoundingClientRect();
                return [...range.getClientRects()].some(
                  (r) => r.width > 1 && (r.right > edge.right + 1 || r.left < edge.left - 1),
                );
              })
              .map((cell) => cell.textContent),
          };
        });
      }, WIDEST);
      expect(tables.map((t) => t.name)).toEqual(["AFC East", "AFC West", "NFC East"]);
      for (const t of tables) {
        expect(t.cut, `${t.name} is cut off`).toBeLessThanOrEqual(1);
        expect(t.spills, t.name).toEqual([]);
        expect(t.tallest, `${t.name}: a row on two lines`).toBeLessThan(34);
        expect(t.columns, t.name).toEqual(tables[0]!.columns);
      }
      // One column of divisions, and the two conferences side by side only where both fit whole.
      const [afc, west, nfc] = tables as [
        (typeof tables)[0],
        (typeof tables)[0],
        (typeof tables)[0],
      ];
      expect(west.left).toBe(afc.left);
      expect(west.top).toBeGreaterThan(afc.top);
      if (width >= 1536) {
        expect(nfc.left).toBeGreaterThan(afc.left + 600);
        expect(nfc.top).toBe(afc.top);
      } else expect(nfc.left).toBe(afc.left);
    });
});
