// What the proxy does when it can't check the session. Letting the request through would open the
// site, and redirecting to /login would look like being signed out.
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const getSession = vi.hoisted(() => vi.fn());
vi.mock("@/lib/server/auth", () => ({
  authConfigured: () => true,
  getAuth: () => ({ api: { getSession } }),
}));
import { proxy } from "@/proxy";

const request = (path: string) => new NextRequest(`http://localhost:3200${path}`);

describe("proxy when the session check fails", () => {
  afterEach(() => vi.restoreAllMocks());

  it("answers 503 to pages and the API, and never lets the request through", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    getSession.mockRejectedValue(new Error("Failed query: select\nparams: secret-token"));
    for (const path of ["/ratings", "/api/games"]) {
      const res = await proxy(request(path));
      expect(res.status).toBe(503);
      expect(res.headers.get("x-middleware-next")).toBeNull();
    }
    expect(error).toHaveBeenCalledTimes(2);
    expect(JSON.stringify(error.mock.calls)).not.toContain("secret-token");
  });

  it("still sends signed-out visitors to the login page", async () => {
    getSession.mockResolvedValue(null);
    const res = await proxy(request("/ratings"));
    expect(res.headers.get("location")).toBe("http://localhost:3200/login?next=%2Fratings");
  });
});
