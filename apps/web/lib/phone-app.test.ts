import { describe, expect, it } from "vitest";
import { TAB_ICONS } from "@/components/nav-icons";
import { NAV_TABS } from "@/lib/navigation";
import { away, AWAY_MS, installedPhone, MAX_PULL, rubber, THRESHOLD } from "@/lib/phone-app";

const device = (queries: string[], standalone?: boolean) =>
  ({
    matchMedia: (q: string) => ({ matches: queries.includes(q) }),
    navigator: { standalone },
  }) as unknown as Window;
const STANDALONE = "(display-mode: standalone)";
const TOUCH = "(pointer: coarse)";

describe("the Home Screen app", () => {
  it("is a phone opened without browser bars, not a tab or a computer", () => {
    expect(installedPhone(device([STANDALONE, TOUCH]))).toBe(true);
    expect(installedPhone(device([TOUCH], true))).toBe(true); // older iPhones
    expect(installedPhone(device([TOUCH]))).toBe(false);
    expect(installedPhone(device([STANDALONE]))).toBe(false);
  });

  it("refreshes on return only after five minutes away", () => {
    expect(away(null, AWAY_MS)).toBe(false);
    expect(away(0, AWAY_MS - 1)).toBe(false);
    expect(away(0, AWAY_MS)).toBe(true);
  });

  it("resists the pull more the further it goes", () => {
    expect(rubber(0)).toBe(0);
    expect(rubber(140)).toBe(THRESHOLD);
    expect(rubber(10_000)).toBeLessThan(MAX_PULL);
  });
});

it("every tab has an icon for the bottom bar", () => {
  expect(Object.keys(TAB_ICONS).sort()).toEqual(NAV_TABS.map((t) => t.label).sort());
});
