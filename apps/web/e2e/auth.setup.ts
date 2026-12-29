import { createDb } from "@marketscope/db";
import { expect, test as setup } from "@playwright/test";
import { E2E_MEMBER, E2E_USER, MEMBER_STORAGE_STATE, STORAGE_STATE } from "./e2e-user";

// Signs each account in once through the real login page and saves its session for the other tests.
for (const [user, path] of [
  [E2E_USER, STORAGE_STATE],
  [E2E_MEMBER, MEMBER_STORAGE_STATE],
] as const) {
  setup(`sign in as ${user.username}`, async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Username or email").fill(user.username);
    await page.getByLabel("Password", { exact: true }).fill(user.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/ratings$/);
    await page.context().storageState({ path });
  });
}

// Setup's sign-ins would otherwise use up part of the five a minute that auth.spec.ts needs.
setup.afterAll(async () => {
  const { sql, close } = createDb(
    process.env.E2E_DATABASE_URL ?? "postgres://localhost:5432/marketscope_e2e_test",
    { max: 1 },
  );
  await sql`DELETE FROM auth_rate_limits`;
  await close();
});
