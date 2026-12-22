import { describe, expect, it } from "vitest";
import { describeError } from "./log";

describe("describeError", () => {
  it("keeps the query and the reason, never the parameter values", () => {
    const cause = Object.assign(new Error("canceling statement due to statement timeout"), {
      code: "57014",
    });
    // Drizzle's message format; auth.integration.test.ts checks a real one.
    const err = new Error(
      "Failed query: select * from auth_sessions where token = $1\nparams: secret-token",
      { cause },
    );
    const described = describeError(err);
    expect(described).toEqual({
      message: "Failed query: select * from auth_sessions where token = $1",
      code: "57014",
      cause: "canceling statement due to statement timeout",
    });
  });
  it("says little about anything that isn't an error", () => {
    expect(describeError({ token: "secret-token" })).toEqual({ message: "Unknown error" });
  });
});
