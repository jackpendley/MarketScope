import { expect, type Page } from "@playwright/test";

// MS-173: at every window size, no table is cut off by its box and no short value breaks onto two lines.
export const WIDTHS = [390, 768, 1024, 1280, 1440, 1536, 1728, 1920];

/**
 * What is wrong with the tables on the page. Two patterns may be wider than their box, because they scroll
 * beside a fixed first column on purpose: phone-sticky under 640 px, wide-scroll from there to 1279 px.
 *
 * A short value is a cell of up to 28 characters in a column where every cell is that short, or any cell of
 * that length that starts with a number. Long notes and labels may wrap, and so may a heading between its
 * words. Phones stack cells into cards, where a value has a third of the screen, so wrapping is not checked.
 */
const tableProblems = (page: Page) =>
  page.evaluate(() => {
    const SHORT = 28;
    const width = window.innerWidth;
    const phone = width < 640;
    const problems = new Set<string>();
    const shown = (e: Element) =>
      e.checkVisibility({ visibilityProperty: true }) && e.getBoundingClientRect().width > 1;

    /** The cell's text by line box: inline text runs together, a block starts a new piece. */
    const pieces = (cell: Element) => {
      const found = new Map<Element, { text: string; rects: DOMRect[]; words: string[] }>();
      const walk = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) {
        const node = walk.currentNode as Text;
        let owner = node.parentElement!;
        if (!node.data.trim() || !shown(owner) || owner.closest("select")) continue;
        while (owner !== cell && getComputedStyle(owner).display === "inline")
          owner = owner.parentElement!;
        const range = document.createRange();
        const piece = found.get(owner) ?? { text: "", rects: [], words: [] };
        piece.text += node.data;
        range.selectNodeContents(node);
        piece.rects.push(...range.getClientRects());
        // Words and times that must stay whole wherever they are.
        for (const m of node.data.matchAll(/\d{1,2}:\d\d [AP]M( [A-Z]{2,5})?|\S+/g)) {
          range.setStart(node, m.index);
          range.setEnd(node, m.index + m[0].length);
          const tops = new Set([...range.getClientRects()].map((r) => Math.round(r.top)));
          if (tops.size > 1 && (m[0].length <= 8 || /[AP]M/.test(m[0]))) piece.words.push(m[0]);
        }
        found.set(owner, piece);
      }
      return [...found.values()].map(({ text, rects, words }) => {
        let lines = 0;
        let bottom = -Infinity;
        for (const r of rects.filter((r) => r.width > 0).sort((a, b) => a.top - b.top))
          if (r.top >= bottom - 3) {
            lines++;
            bottom = r.bottom;
          }
        return { text: text.trim().replace(/\s+/g, " "), lines, rects, words };
      });
    };

    for (const table of document.querySelectorAll<HTMLTableElement>("main table")) {
      if (!shown(table)) continue;
      const name = (table.caption?.textContent ?? table.getAttribute("aria-label") ?? "table")
        .trim()
        .slice(0, 50);
      let box = table.parentElement!;
      while (box.id !== "main" && getComputedStyle(box).overflowX === "visible")
        box = box.parentElement!;
      const scrolls = table.matches(phone ? ".phone-sticky" : width < 1280 ? ".wide-scroll" : "#_");
      if (!scrolls && table.scrollWidth > box.clientWidth + 1)
        problems.add(`${name}: ${table.scrollWidth} px wide in a box of ${box.clientWidth}`);
      if (box.getBoundingClientRect().right > width + 1) problems.add(`${name}: box off the page`);
      if (phone) continue;

      const longest: number[] = [];
      const cells = [...table.querySelectorAll<HTMLTableCellElement>("tbody > tr > *")]
        .filter((c) => c.colSpan === 1 && shown(c))
        .map((cell) => ({ cell, pieces: pieces(cell) }));
      for (const { cell, pieces } of cells)
        for (const p of pieces)
          longest[cell.cellIndex] = Math.max(longest[cell.cellIndex] ?? 0, p.text.length);
      for (const { cell, pieces } of cells) {
        const edge = cell.getBoundingClientRect();
        for (const p of pieces) {
          const short = p.text.length <= SHORT;
          if (
            p.lines > 1 &&
            short &&
            (longest[cell.cellIndex]! <= SHORT || /^[+\-−$]?\d/.test(p.text))
          )
            problems.add(`${name}: "${p.text}" wraps`);
          for (const word of p.words) problems.add(`${name}: "${word}" is split`);
          if (p.rects.some((r) => r.right > edge.right + 1 || r.left < edge.left - 1))
            problems.add(`${name}: "${p.text.slice(0, 40)}" runs out of its cell`);
        }
      }
      for (const cell of table.querySelectorAll("thead th"))
        if (shown(cell))
          for (const p of pieces(cell))
            for (const word of p.words) problems.add(`${name}: heading "${word}" is split`);
    }
    const { scrollWidth } = document.documentElement;
    if (scrollWidth > width) problems.add(`the page itself scrolls sideways (${scrollWidth} px)`);
    return [...problems];
  });

const openDetails = (page: Page) =>
  page.evaluate(() =>
    document.querySelectorAll<HTMLDetailsElement>("main details").forEach((d) => (d.open = true)),
  );

/**
 * Text is wider in some fonts than in the Mac's: Linux falls back to DejaVu Sans, which is as wide as
 * Verdana. Each table has to fit in both, whatever computer runs this.
 */
export const FONTS = { default: null, wide: 'Verdana, "DejaVu Sans", sans-serif' } as const;

export const setFont = (page: Page, font: string | null) =>
  page.evaluate((font) => {
    if (font) document.documentElement.style.setProperty("--font-sans", font);
    else document.documentElement.style.removeProperty("--font-sans");
  }, font);

/** Makes every time as wide as a time gets, so the result doesn't depend on when the test data was made. */
const widestTimes = (page: Page) =>
  page.evaluate(() => {
    for (const table of document.querySelectorAll("main table")) {
      const texts = document.createTreeWalker(table, NodeFilter.SHOW_TEXT);
      while (texts.nextNode()) {
        const node = texts.currentNode;
        const wide = node
          .nodeValue!.replace(/\b\d{1,2}:\d\d [AP]M\b/g, "12:58 AM")
          .replace(/\b(Mon|Tue|Thu|Fri|Sat|Sun), /g, "Wed, ")
          .replace(/\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}\b/g, "Nov 28");
        if (wide !== node.nodeValue) node.nodeValue = wide;
      }
    }
  });

/** Everything wrong with the open page's tables, in both fonts and at every width. */
export async function findTableProblems(page: Page, name: string): Promise<string[]> {
  const all: string[] = [];
  await openDetails(page);
  await widestTimes(page);
  for (const [label, font] of Object.entries(FONTS)) {
    await setFont(page, font);
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 1000 });
      let found = await tableProblems(page);
      // A chart or a menu may still be settling at the new width.
      for (let tries = 0; found.length > 0 && tries < 5; tries++) {
        await page.waitForTimeout(100);
        found = await tableProblems(page);
      }
      all.push(...found.map((problem) => `${name}, ${width} px, ${label} font: ${problem}`));
    }
  }
  await setFont(page, null);
  return all;
}

export async function expectTablesFit(page: Page, name: string) {
  expect(await findTableProblems(page, name)).toEqual([]);
}
