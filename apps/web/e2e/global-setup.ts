import { execFileSync } from "node:child_process";
import path from "node:path";
import { createDb } from "@marketscope/db";
import { E2E_MEMBER, E2E_USER } from "./e2e-user";

/**
 * Seed the e2e database with deterministic synthetic history through the real collector, then
 * create the e2e accounts through the real account CLI. The seed script refuses database names
 * without "e2e"/"demo".
 */
export default async function globalSetup() {
  const url = process.env.E2E_DATABASE_URL ?? "postgres://localhost:5432/marketscope_e2e_test";
  const root = path.resolve(import.meta.dirname, "../../..");
  execFileSync("pnpm", ["--filter", "@marketscope/collector", "seed:synthetic", "--reset"], {
    cwd: root,
    env: { ...process.env, DATABASE_URL: url },
    stdio: "inherit",
  });
  const { sql, close } = createDb(url, { max: 1 });
  await sql`DELETE FROM auth_users WHERE email IN (${E2E_USER.email}, ${E2E_MEMBER.email})`;
  await sql`DELETE FROM auth_rate_limits`;
  await close();
  for (const user of [E2E_USER, E2E_MEMBER]) {
    execFileSync(
      "pnpm",
      // prettier-ignore
      ["--filter", "@marketscope/web", "-s", "users", "create", "--username", user.username, "--email", user.email, "--password-stdin", "--yes"],
      {
        cwd: root,
        env: { ...process.env, DATABASE_URL: url },
        input: user.password,
        stdio: ["pipe", "inherit", "inherit"],
      },
    );
  }
  // The e2e account is the owner, so the personal pages are covered (ADR-108).
  execFileSync(
    "pnpm",
    // prettier-ignore
    ["--filter", "@marketscope/web", "-s", "users", "set-role", "--user", E2E_USER.username, "--role", "owner", "--yes"],
    { cwd: root, env: { ...process.env, DATABASE_URL: url }, stdio: "inherit" },
  );
}
