import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { SYNTHETIC_SEASON, syntheticGameId } from "./synthetic-season";

declare global {
  interface Window {
    /** Set by the Home Screen app test to act out leaving and reopening the app. */
    shown?: DocumentVisibilityState;
  }
}

async function expectNoHorizontalScroll(page: Page) {
  const { scrollWidth, clientWidth } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth);
}

test("board, detail, and history fit a phone screen without horizontal scrolling", async ({
  page,
}) => {
  await page.goto("/nfl");
  await expect(page.getByRole("heading", { name: "NFL Odds Board" })).toBeVisible();
  await expectNoHorizontalScroll(page);

  await page.locator("section[aria-labelledby^='evt-']").first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Feed coverage" })).toBeVisible();
  await expectNoHorizontalScroll(page);

  await page.getByRole("link", { name: /Open market replay/ }).click();
  await expect(page.locator("figure").first()).toBeVisible();
  await expectNoHorizontalScroll(page);
});

test("ratings and team pages fit a phone screen (tables scroll inside their card)", async ({
  page,
}) => {
  await page.goto("/ratings");
  await expect(page.getByRole("heading", { name: "MarketScope Ratings" })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/teams/KC");
  await expect(page.getByRole("heading", { name: /Kansas City Chiefs/ })).toBeVisible();
  await expectNoHorizontalScroll(page);
});

test("matchups, the model scorecard and the game panel fit a phone screen", async ({ page }) => {
  await page.goto("/matchups");
  await expect(page.getByRole("heading", { name: "Matchups" })).toBeVisible();
  // Both results for a starter in doubt, and the replacement's for one who is out (MS-165).
  await expect(page.getByTestId("qb-LV")).toContainText("Model estimate if Synthetic Backup LV");
  await expect(page.getByTestId("qb-PHI")).toContainText("Synthetic QB PHI is out");
  await expectNoHorizontalScroll(page);
  await page.goto(`/matchups/${syntheticGameId(4, "LV", "LAC")}/injuries`);
  await expect(page.getByRole("heading", { name: /^Injuries:/ })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/model");
  await expect(page.getByRole("heading", { name: "Model scorecard" })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/projections");
  await expect(page.getByRole("heading", { name: "Season projections" })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/research");
  await expect(page.getByRole("heading", { name: "Research", level: 1 })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/systems");
  await expect(page.getByRole("heading", { name: "Systems", level: 1 })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/portfolio");
  await expect(page.getByRole("heading", { name: "Portfolio", level: 1 })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/portfolio/benchmarks");
  await expect(page.getByRole("heading", { name: "Benchmarks", level: 1 })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/ml-lab");
  await expect(page.getByRole("heading", { name: "ML Lab", level: 1 })).toBeVisible();
  await expectNoHorizontalScroll(page);
  await page.goto("/nfl");
  await page.locator("section[aria-labelledby^='evt-']").first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Model estimate" })).toBeVisible();
  await expectNoHorizontalScroll(page);
});

// The phone layout itself (MS-123, MS-124). The desktop project also runs this file, so these skip there.
test.describe("phone layout", () => {
  test.skip(({ isMobile }) => !isMobile, "phone project only");

  const PAGES = [
    "/nfl",
    "/nfl?view=price",
    "/nfl?view=value&days=14",
    "/replay",
    "/matchups",
    `/matchups/${syntheticGameId(4, "LV", "LAC")}/injuries`,
    `/matchups/${syntheticGameId(4, "PHI", "DAL")}/injuries`,
    "/ratings",
    `/ratings?season=${SYNTHETIC_SEASON - 1}`,
    "/projections",
    "/teams/KC",
    `/teams/PHI?season=${SYNTHETIC_SEASON - 1}`,
    "/players",
    "/players/stats",
    "/players?kind=current",
    "/players/SYN-BUF-QB-1",
    "/account",
    "/portfolio",
    "/portfolio/systems/synthetic-prices-0",
    "/portfolio/benchmarks",
    "/portfolio/bets",
    "/portfolio/bonuses?amount=200",
    "/research",
    "/systems",
    "/signals",
    "/ml-lab",
    "/methods",
    "/model",
    "/data",
  ];

  const gameHref = async (page: Page) => {
    await page.goto("/nfl");
    const link = page.locator("section[aria-labelledby^='evt-']").first().getByRole("link").first();
    return (await link.getAttribute("href"))!;
  };

  /** Controls too small to tap (44 px) or whose text makes iOS zoom in (under 16 px). */
  const badControls = (page: Page) =>
    page.evaluate(() => {
      const bad: string[] = [];
      const shown = (e: Element) => e.checkVisibility() && e.getBoundingClientRect().width > 1;
      const selector = "header a, nav a, button, select, textarea, input, .phone-button";
      for (const e of [...document.querySelectorAll(selector)].filter(shown)) {
        const type = e.getAttribute("type") ?? "";
        const small = type === "checkbox" || type === "radio";
        // A checkbox is tapped through its label.
        const target = small ? (e.closest("label") ?? e) : e;
        const height = Math.round(target.getBoundingClientRect().height);
        const text = (e.textContent || e.getAttribute("name") || "").trim().slice(0, 30);
        if (height < (small ? 24 : 44)) bad.push(`${e.tagName} "${text}" is ${height} px tall`);
        const field = /SELECT|TEXTAREA|INPUT/.test(e.tagName) && !small && type !== "range";
        if (field && parseFloat(getComputedStyle(e).fontSize) < 16) bad.push(`"${text}" zooms`);
      }
      return bad;
    });

  /** At the end of the page, the footer's last line is above the tab bar. */
  const expectClearOfTabBar = async (page: Page) => {
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    const bar = (await page.getByRole("navigation", { name: "Primary" }).boundingBox())!;
    const last = (await page.locator("footer p").last().boundingBox())!;
    expect(last.y + last.height).toBeLessThanOrEqual(bar.y);
  };

  for (const width of [320, 375, 390, 430]) {
    test(`every page fits a ${width} px phone, clear of the tab bar`, async ({ page }) => {
      test.setTimeout(90_000);
      await page.setViewportSize({ width, height: 800 });
      const game = await gameHref(page);
      for (const path of [...PAGES, game, `${game}/history`]) {
        await test.step(path, async () => {
          await page.goto(path);
          await expect(page.locator("main h1").first()).toBeVisible();
          await expectNoHorizontalScroll(page);
          await expectClearOfTabBar(page);
        });
      }
    });
  }

  test("controls are big enough to tap and never make iOS zoom in", async ({ page }) => {
    test.setTimeout(60_000);
    const game = await gameHref(page);
    for (const path of [...PAGES, game, `${game}/history`]) {
      await page.goto(path);
      await expect(page.locator("main h1").first()).toBeVisible();
      expect.soft(await badControls(page), path).toEqual([]);
    }
  });

  test("pages have no automated accessibility violations at phone size", async ({ page }) => {
    test.setTimeout(120_000);
    const game = await gameHref(page);
    for (const path of [...PAGES, game, `${game}/history`]) {
      await page.goto(path);
      await expect(page.locator("main h1").first()).toBeVisible();
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect
        .soft(
          violations.map((v) => `${v.id}: ${v.nodes[0]?.target.join(" ")}`),
          path,
        )
        .toEqual([]);
    }
  });

  test("the board shows a game on the first screen, with all five books side by side", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/nfl");
    const bar = (await page.getByRole("navigation", { name: "Primary" }).boundingBox())!;
    const table = page.locator("main table").first();
    const firstRow = (await table.locator("tbody tr").first().boundingBox())!;
    expect(firstRow.y + firstRow.height).toBeLessThan(bar.y);
    const books = table.getByRole("columnheader");
    await expect(books).toHaveCount(6); // the market, then five books
    for (const book of await books.all()) {
      const box = (await book.boundingBox())!;
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(390);
    }
  });

  test("the site opens on Ratings, with Odds in the middle of the tab bar", async ({ page }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/ratings$/);
    const manifest = await (await page.request.get("/manifest.webmanifest")).json();
    expect(manifest.start_url).toBe("/ratings");
    const odds = page
      .getByRole("navigation", { name: "Primary" })
      .getByRole("link", { name: "Odds" });
    const box = (await odds.boundingBox())!;
    expect(Math.abs(box.x + box.width / 2 - page.viewportSize()!.width / 2)).toBeLessThan(2);
    await odds.click();
    await expect(page).toHaveURL(/\/nfl$/);
  });

  test("the tab bar and section tabs move between pages", async ({ page }) => {
    await page.goto("/nfl");
    const tabs = page.getByRole("navigation", { name: "Primary" });
    await tabs.getByRole("link", { name: "Ratings" }).click();
    await expect(page).toHaveURL(/\/ratings$/);
    await expect(tabs.getByRole("link", { name: "Ratings" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await page.getByRole("link", { name: "Projections" }).click();
    await expect(page.getByRole("heading", { name: "Season projections" })).toBeVisible();
    await page.getByRole("link", { name: /^Account/ }).click();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  });

  test("filters open from their summary, and an introduction opens with More", async ({ page }) => {
    await page.goto("/nfl");
    const apply = page.getByRole("button", { name: "Apply" });
    await expect(apply).toBeHidden();
    await page.getByRole("button", { name: /7 days/ }).click();
    await page.getByRole("combobox", { name: "Kickoff within" }).selectOption("14");
    await apply.click();
    await expect(page).toHaveURL(/days=14/);
    await expect(apply).toBeHidden(); // applied, so the results show instead of the form
    await expect(page.getByRole("button", { name: /14 days/ })).toBeInViewport();
    await page.goto("/ratings");
    await page.getByRole("button", { name: "More" }).click();
    await expect(page.getByRole("button", { name: "Less" })).toBeVisible();
    // The conference applies as soon as it is picked: phones have no Show button.
    await page.getByRole("combobox", { name: "Conference" }).selectOption("AFC");
    await expect(page).toHaveURL(/conf=AFC/);
  });

  test("ratings keep the team in view while the rest scrolls", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/ratings");
    const row = page.locator("main table tbody tr").first();
    for (const column of [2, 3, 4, 5]) {
      const box = (await row.locator("> *").nth(column).boundingBox())!;
      expect(box.x + box.width).toBeLessThanOrEqual(390);
    }
    const team = row.locator("> *").nth(1);
    const before = (await team.boundingBox())!.x;
    await page.locator("main table").evaluate((t) => (t.parentElement!.scrollLeft = 300));
    expect((await team.boundingBox())!.x).toBeLessThanOrEqual(before);
    expect((await team.boundingBox())!.x).toBeGreaterThan(0);
  });

  test("on a phone turned sideways, every ratings row is one line and the columns fit", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 844, height: 390 });
    // The finished season has two-digit records ("16-5"), which used to split at the hyphen.
    await page.goto(`/ratings?season=${SYNTHETIC_SEASON - 1}`);
    const table = page.getByRole("table", { name: /^Ratings/ });
    await expect(table.getByRole("cell", { name: /^\d{2}-\d/ }).first()).toBeVisible();
    const heights = await table
      .locator("tbody tr")
      .evaluateAll((rows) => rows.map((r) => r.getBoundingClientRect().height));
    expect(Math.max(...heights) - Math.min(...heights)).toBeLessThan(1);
    expect(Math.max(...heights)).toBeLessThan(40);
    await expect(table.getByText("KC", { exact: true })).toBeVisible();

    await page.goto("/ratings");
    await expect(table).toBeVisible();
    const hidden = await table.evaluate(
      ({ parentElement: box }) => box!.scrollWidth - box!.clientWidth,
    );
    expect(hidden).toBe(0);
  });

  test("the Home Screen app refreshes when pulled down, and when reopened after a while", async ({
    page,
  }) => {
    await page.clock.install();
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "standalone", { value: true }); // what an iPhone sets
      Object.defineProperty(document, "visibilityState", { get: () => window.shown ?? "visible" });
    });
    await page.goto("/nfl", { waitUntil: "networkidle" });
    let refreshes = 0;
    page.on("request", (r) => {
      if (r.headers()["rsc"] && new URL(r.url()).pathname === "/nfl") refreshes += 1;
    });

    const touch = await page.context().newCDPSession(page);
    const pull = async (distance: number) => {
      const at = (y: number) => ({ touchPoints: [{ x: 200, y }] });
      await touch.send("Input.dispatchTouchEvent", { type: "touchStart", ...at(200) });
      for (let y = 0; y <= distance; y += 20)
        await touch.send("Input.dispatchTouchEvent", { type: "touchMove", ...at(200 + y) });
      await touch.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    };
    await pull(60); // let go too early
    await page.clock.runFor(1_000);
    expect(refreshes).toBe(0);
    await pull(240);
    await expect.poll(() => refreshes).toBe(1);
    await page.waitForLoadState("networkidle");
    await page.clock.runFor(9_000);
    await expect(page.locator("main")).not.toHaveAttribute("style", /translate/);

    const leaveFor = async (minutes: number) => {
      const show = (state: "hidden" | "visible") =>
        page.evaluate((s) => {
          window.shown = s;
          document.dispatchEvent(new Event("visibilitychange"));
        }, state);
      await show("hidden");
      await page.clock.fastForward(minutes * 60_000);
      await show("visible");
    };
    await leaveFor(1);
    expect(refreshes).toBe(1);
    await leaveFor(6);
    await expect.poll(() => refreshes).toBe(2);
  });

  test.describe("signed out", () => {
    test.use({ storageState: { cookies: [], origins: [] } });
    test("the sign-in page fits a phone and its controls are big enough", async ({ page }) => {
      await page.setViewportSize({ width: 320, height: 800 });
      await page.goto("/login");
      await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
      await expectNoHorizontalScroll(page);
      expect(await badControls(page)).toEqual([]);
    });
  });
});
