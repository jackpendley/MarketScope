import { describe, expect, it } from "vitest";
import { isTimeZone } from "./time-zone";

describe("isTimeZone", () => {
  it("takes real zones, old names included", () => {
    for (const zone of ["America/Phoenix", "Europe/London", "Asia/Calcutta", "UTC", "Etc/GMT+5"])
      expect(isTimeZone(zone), zone).toBe(true);
  });

  it("refuses anything else a browser could send", () => {
    for (const zone of [
      "",
      "Arizona",
      "-07:00",
      "+05:30",
      "America/Phoenix\n",
      '"><script>',
      null,
      7,
    ])
      expect(isTimeZone(zone), String(zone)).toBe(false);
    expect(isTimeZone(`America/${"x".repeat(80)}`)).toBe(false);
  });
});
