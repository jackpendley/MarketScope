import { randomUUID } from "node:crypto";

// The synthetic e2e account, created fresh in the e2e database on every run. Its password is
// generated per run in the Playwright main process (which loads this file first) and inherited by
// the worker processes through the environment, so no credential is committed.
process.env.E2E_USER_PASSWORD ??= `E2e!-${randomUUID()}`; // capital + special: meets the rule

export const E2E_USER = {
  username: "e2e_tester",
  email: "e2e@example.com",
  password: process.env.E2E_USER_PASSWORD,
};
/** An invited reader without the owner role: must never see personal pages (ADR-108). */
export const E2E_MEMBER = {
  username: "e2e_member",
  email: "e2e-member@example.com",
  password: process.env.E2E_USER_PASSWORD,
};
export const STORAGE_STATE = "e2e/.auth/user.json";
export const MEMBER_STORAGE_STATE = "e2e/.auth/member.json";
/** Where every test's reader is, unless it says otherwise (times.spec.ts). */
export const ZONE = "America/Phoenix";
