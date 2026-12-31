import { createDb } from "@marketscope/db";
import { expect, test, type Page } from "@playwright/test";
import { formatDateHeading, formatKickoff, zoneName } from "../lib/time";
import { MEMBER_STORAGE_STATE, STORAGE_STATE, ZONE } from "./e2e-user";

const ZONES = ["America/Phoenix", "America/Los_Angeles", "America/New_York", "Europe/London"];

/** Every kickoff on the board is on this clock, under this clock's day. */
async function boardIsIn(page: Page, zone: string) {
  const groups = page.locator("section[data-day]");
  await expect(groups.first()).toBeVisible();
  const days = await groups.evaluateAll((sections) =>
    sections.map((s) => ({
      heading: s.querySelector("h2")!.textContent!,
      games: [...s.querySelectorAll("time")].map((t) => [t.dateTime, t.textContent!] as const),
    })),
  );
  expect(days.flatMap((d) => d.games).length).toBeGreaterThan(1);
  for (const { heading, games } of days)
    for (const [iso, text] of games) {
      expect(text).toBe(formatKickoff(iso, zone));
      expect(heading).toBe(formatDateHeading(iso, zone));
    }
}

/** Notes every frame in which the page showed a time in one of these zones, across reloads. */
async function watchFor(page: Page, wrong: string) {
  await page.addInitScript((names) => {
    const look = () => {
      const seen = document.documentElement && getComputedStyle(document.documentElement);
      const wrongTime = new RegExp(`[AP]M (${names})\\b`).test(document.body?.innerText ?? "");
      if (seen?.visibility === "visible" && wrongTime) sessionStorage.setItem("flash", "yes");
      requestAnimationFrame(look);
    };
    requestAnimationFrame(look);
  }, wrong);
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  return async () => {
    expect(await page.evaluate(() => sessionStorage.getItem("flash"))).toBeNull();
    expect(problems).toEqual([]);
  };
}
const others = (zone: string) =>
  [...new Set(ZONES.flatMap((z) => [zoneName(z, "2027-01-05"), zoneName(z, "2026-07-05")]))]
    .filter((n) => n !== zoneName(zone, Date.now()))
    .map((n) => n.replace("+", "\\+"))
    .join("|");

for (const zone of ZONES)
  test.describe(zone, () => {
    test.use({ timezoneId: zone });

    test("a first visit shows its own times, never the wrong ones first", async ({
      page,
      context,
    }) => {
      await context.clearCookies({ name: "tz" });
      const clean = await watchFor(page, others(zone));
      await page.goto("/nfl");
      await boardIsIn(page, zone);
      expect((await context.cookies()).find((c) => c.name === "tz")?.value).toBe(zone);
      await clean();
    });
  });

test.describe("a reader who has moved", () => {
  test.use({ timezoneId: "Europe/London" });

  test("the saved zone gives way to the browser's", async ({ page }) => {
    // The saved session comes from Phoenix.
    const clean = await watchFor(page, "MST");
    await page.goto("/nfl");
    await boardIsIn(page, "Europe/London");
    await clean();
  });

  test("charts and the line-change table use it too", async ({ page }) => {
    await page.goto("/nfl");
    await page
      .locator("section[aria-labelledby^='evt-']")
      .first()
      .getByRole("link")
      .first()
      .click();
    await page.getByRole("link", { name: /Open market replay/ }).click();
    await expect(page.getByTestId("replay-time")).toContainText(/GMT|BST/);
    await expect(page.getByText(/\(times in GMT(\+1)?\)/).first()).toBeVisible();
    await expect(page.getByRole("columnheader", { name: /^Time \(GMT(\+1)?\)$/ })).toBeVisible();
  });
});

test("an app left open follows the phone when it comes back into view", async ({ page }) => {
  await page.goto("/nfl");
  await boardIsIn(page, ZONE);
  await page.evaluate(() => {
    const real = Intl.DateTimeFormat.prototype.resolvedOptions;
    Intl.DateTimeFormat.prototype.resolvedOptions = function () {
      return { ...real.call(this), timeZone: "America/Los_Angeles" };
    };
    window.dispatchEvent(new Event("focus"));
  });
  await expect(page.locator("section[data-day] time").first()).toContainText(/P[SD]T/);
  await boardIsIn(page, "America/Los_Angeles");
});

test("a guess comes from Vercel's header, and a cookie that isn't a zone is ignored", async ({
  playwright,
  baseURL,
}) => {
  const visit = async (cookie: string | null, guess?: string) => {
    const request = await playwright.request.newContext({
      baseURL: baseURL!,
      storageState: STORAGE_STATE,
      extraHTTPHeaders: guess ? { "x-vercel-ip-timezone": guess } : {},
    });
    const { cookies } = await request.storageState();
    const kept = cookies.filter((c) => c.name !== "tz").map((c) => `${c.name}=${c.value}`);
    const res = await request.get("/nfl", {
      headers: { cookie: [...kept, ...(cookie === null ? [] : [`tz=${cookie}`])].join("; ") },
    });
    expect(res.status()).toBe(200);
    expect(res.headers()["cache-control"]).toMatch(/no-store/); // one reader's page is never another's
    const html = await res.text();
    await request.dispose();
    return html.match(/[AP]M ([A-Z]{2,4}(?:\+1)?)</)![1];
  };
  const short = (zone: string) => zoneName(zone, Date.now());
  expect(await visit(null, "America/Los_Angeles")).toBe(short("America/Los_Angeles"));
  expect(await visit(ZONE, "America/Los_Angeles")).toBe(short(ZONE));
  expect(await visit(null, "Nowhere/Land")).toBe(short("America/New_York"));
  for (const bad of ["Moon/Base", "</script><b>", "-07:00", ""])
    expect(await visit(bad), bad).toBe(short("America/New_York"));
});

test("the owner's zone is kept for phone alerts, and nobody else's", async ({ page, browser }) => {
  await page.goto("/account");
  await expect(
    page.getByText(/None from midnight to 4 am where you last opened the site/),
  ).toContainText(`(${zoneName(ZONE, Date.now())} now)`);
  const member = await browser.newContext({ storageState: MEMBER_STORAGE_STATE, timezoneId: ZONE });
  await (await member.newPage()).goto("/ratings");
  await member.close();
  const { sql, close } = createDb(
    process.env.E2E_DATABASE_URL ?? "postgres://localhost:5432/marketscope_e2e_test",
    { max: 1 },
  );
  // Other tests open the owner's pages in other zones at the same time, so any of them may be the last.
  await expect
    .poll(
      async () => (await sql`SELECT time_zone FROM auth_users WHERE role = 'owner'`)[0]!.time_zone,
    )
    .toMatch(/^(America|Europe)\//);
  const members = await sql`SELECT time_zone FROM auth_users WHERE role = 'member'`;
  expect(members.map((m) => m.time_zone)).toEqual(members.map(() => null));
  await close();
});
