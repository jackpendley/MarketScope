import { expect, type Locator, type Page } from "@playwright/test";

/**
 * Put `control` at the top of the window, use it, and check that it is still there afterward. The scroll
 * offset itself may change: when something above the control grows or shrinks, the browser makes up for
 * it. It may never reach the top on the way, as it would in a reload or behind a short loading state.
 */
export async function staysPut(
  page: Page,
  control: Locator,
  act: () => Promise<unknown>,
  url: RegExp,
) {
  const top = () => control.evaluate((el) => el.getBoundingClientRect().top);
  await control.evaluate((el) => el.scrollIntoView({ block: "start" }));
  const start = await page.evaluate(() => {
    const w = window as typeof window & { lowest?: number };
    w.lowest = window.scrollY;
    const watch = () => {
      w.lowest = Math.min(w.lowest!, window.scrollY);
      requestAnimationFrame(watch);
    };
    watch();
    return window.scrollY;
  });
  expect(start, "the page must be scrolled for this to test anything").toBeGreaterThan(20);
  const before = await top();
  await act();
  await expect(page).toHaveURL(url);
  await page.waitForTimeout(300); // the router scrolls just after the new page is in
  const lowest = await page.evaluate(
    () => (window as typeof window & { lowest?: number }).lowest ?? "reloaded",
  );
  expect(lowest).not.toBe("reloaded");
  expect(lowest).toBeGreaterThan(20);
  expect(Math.abs((await top()) - before)).toBeLessThanOrEqual(2);
}
