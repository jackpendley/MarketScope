import type { Page } from "@playwright/test";

/** Open a page the way a reader does: its tab, then its section inside that tab. */
export async function openSection(page: Page, tab: string, section?: string) {
  await page.goto("/nfl");
  await page
    .getByRole("navigation", { name: "Primary" })
    .getByRole("link", { name: tab, exact: true })
    .click();
  if (section)
    await page
      .getByRole("navigation", { name: `${tab} sections` })
      .getByRole("link", { name: section, exact: true })
      .click();
}
