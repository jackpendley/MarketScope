import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import {
  formatDateHeading,
  formatDay,
  formatKickoff,
  formatTime,
  formatTimestamp,
  isoDay,
  zoneName,
} from "./time";
import { zoneScript } from "./time-zone-script";

const NIGHT = "2027-01-04T01:20:00.000Z"; // Sunday night, 8:20 pm in New York
const ZONES = ["America/Phoenix", "America/Los_Angeles", "America/New_York", "Europe/London"];

describe("times in the reader's zone", () => {
  it("shows one moment on four clocks, each with its zone", () => {
    expect(ZONES.map((z) => formatKickoff(NIGHT, z))).toEqual([
      "Sun, 6:20 PM MST",
      "Sun, 5:20 PM PST",
      "Sun, 8:20 PM EST",
      "Mon, 1:20 AM GMT",
    ]);
    expect(formatTimestamp(NIGHT, "America/Phoenix")).toBe("Jan 3, 6:20 PM MST");
    expect(formatTime("exact", NIGHT, "Europe/London")).toBe("Mon, Jan 4, 1:20:00 AM GMT");
  });

  it("puts a late game on the reader's own day", () => {
    expect(ZONES.map((z) => formatDateHeading(NIGHT, z))).toEqual([
      "Sunday, January 3",
      "Sunday, January 3",
      "Sunday, January 3",
      "Monday, January 4",
    ]);
    expect([formatDay(NIGHT, ZONES[0]!), formatDay(NIGHT, ZONES[3]!)]).toEqual(["Jan 3", "Jan 4"]);
    expect(ZONES.map((z) => isoDay(NIGHT, z)).slice(2)).toEqual(["2027-01-03", "2027-01-04"]);
  });

  it("follows daylight saving, which Arizona doesn't have", () => {
    const names = (at: string) => ZONES.map((z) => zoneName(z, at));
    expect(names(NIGHT)).toEqual(["MST", "PST", "EST", "GMT"]);
    expect(names("2026-09-13T17:00:00Z")).toEqual(["MST", "PDT", "EDT", "GMT+1"]);
  });

  it("is the only place that picks a zone: nothing shown is fixed to one", () => {
    const allowed = new Set([
      "lib/time.ts", // the one formatter
      "lib/server/zone.ts", // the last fallback
      "lib/quarterbacks.ts", // compares ESPN's return date with the NFL's (Eastern) game day
      "lib/boosts-view.ts", // reads and writes the form's clock; an offer's game day is an NFL date
      "components/portfolio-charts.tsx", // formats a plain date that is already the reader's day
    ]);
    const files = ["app", "components", "lib"].flatMap((dir) =>
      readdirSync(dir, { recursive: true, encoding: "utf8" }).map((f) => join(dir, f)),
    );
    const fixed = files.filter(
      (f) =>
        /\.tsx?$/.test(f) &&
        !/\.test\.tsx?$/.test(f) &&
        /America\/|\bEASTERN\b|timeZone:|DateTimeFormat\("|toLocale(Time|Date)String/.test(
          readFileSync(f, "utf8"),
        ),
    );
    expect(fixed.filter((f) => !allowed.has(f))).toEqual([]);
  });
});

describe("the script in the page's head", () => {
  /** Runs it in a pretend browser and says what happened. */
  function run(options: { own: string; cookie?: string; rendered: string; blocked?: boolean }) {
    let cookie = options.cookie ?? "";
    const reload = vi.fn();
    const document = {
      get cookie() {
        return cookie;
      },
      set cookie(value: string) {
        if (!options.blocked) cookie = value.split(";")[0]!;
      },
      createElement: () => ({ remove: vi.fn() }),
      head: { appendChild: vi.fn() },
    };
    const intl = { DateTimeFormat: () => ({ resolvedOptions: () => ({ timeZone: options.own }) }) };
    new Function("Intl", "document", "location", "setTimeout", zoneScript(options.rendered))(
      intl,
      document,
      { protocol: "https:", reload },
      vi.fn(),
    );
    return { cookie, reloads: reload.mock.calls.length, hidden: document.head.appendChild };
  }
  const [PHOENIX, LA] = ZONES as [string, string];

  it("saves the zone and loads again only when the page was made in the wrong one", () => {
    const first = run({ own: PHOENIX, rendered: "America/New_York" });
    expect(first).toMatchObject({ cookie: `tz=${PHOENIX}`, reloads: 1 });
    expect(first.hidden).toHaveBeenCalledOnce();
    expect(run({ own: PHOENIX, rendered: PHOENIX })).toMatchObject({
      cookie: `tz=${PHOENIX}`,
      reloads: 0, // Vercel guessed right
    });
    expect(run({ own: LA, cookie: `a=1; tz=${PHOENIX}`, rendered: PHOENIX }).reloads).toBe(1);
  });

  it("never loads in a circle: without cookies, or when the server refuses the zone", () => {
    expect(run({ own: PHOENIX, rendered: "America/New_York", blocked: true }).reloads).toBe(0);
    expect(
      run({ own: "Moon/Base", cookie: "tz=Moon/Base", rendered: "America/New_York" }).reloads,
    ).toBe(0);
  });
});
