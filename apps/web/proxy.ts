import { NextResponse, type NextRequest } from "next/server";
import { isSameOriginMutation } from "@/lib/same-origin";
import { describeError, log } from "@/lib/log";
import { authConfigured, getAuth } from "@/lib/server/auth";

/**
 * Every page and API route requires a signed-in account (ADR-049, replacing the shared Basic-auth
 * password of ADR-022). The Odds API terms allow showing data in a UI but not serving it as a
 * raw-data API to others, so /api/* needs a session too. Signed-out page requests go to /login;
 * API requests get a JSON 401.
 */
const PUBLIC = ["/login", "/api/auth/"];

export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (!authConfigured()) return new NextResponse("Site access is not configured.", { status: 503 });
  if (
    pathname.startsWith("/api/auth/") &&
    !isSameOriginMutation(
      request.method,
      request.headers.get("origin"),
      request.headers.get("host"),
    )
  )
    return NextResponse.json(
      { error: { code: "FORBIDDEN", message: "Cross-origin request refused." } },
      { status: 403 },
    );
  if (PUBLIC.some((p) => pathname === p || pathname.startsWith(p))) return NextResponse.next();

  let session;
  try {
    session = await getAuth().api.getSession({ headers: request.headers });
  } catch (err) {
    // Couldn't check who this is, which is not "signed out": say so, and let nothing through.
    log("error", "proxy.session_check_failed", { path: pathname, ...describeError(err) });
    return unavailable(pathname);
  }
  if (session) return NextResponse.next();

  if (pathname.startsWith("/api/"))
    return NextResponse.json(
      { error: { code: "UNAUTHENTICATED", message: "Sign in required." } },
      { status: 401 },
    );
  const login = new URL("/login", request.url);
  if (pathname !== "/") login.searchParams.set("next", `${pathname}${search}`);
  return NextResponse.redirect(login);
}

function unavailable(pathname: string) {
  const headers = { "Retry-After": "5", "Cache-Control": "no-store" };
  if (pathname.startsWith("/api/"))
    return NextResponse.json(
      { error: { code: "DATABASE_UNAVAILABLE", message: "Try again in a few seconds." } },
      { status: 503, headers },
    );
  return new NextResponse(
    `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>MarketScope</title><body style="font-family:system-ui;max-width:32rem;margin:4rem auto;padding:0 1rem"><h1 style="font-size:1.25rem">The database didn’t answer.</h1><p>This is usually brief. <a href="">Try again</a></p></body></html>`,
    { status: 503, headers: { ...headers, "Content-Type": "text/html; charset=utf-8" } },
  );
}

export const config = {
  // Everything except static assets, the dependency-free liveness check, and the files a phone fetches
  // without cookies to add the site to its Home Screen (MS-117). None of them hold data.
  matcher: [
    "/((?!_next/static|_next/image|favicon.ico|api/health/live|manifest.webmanifest$|sw.js$|icon(?:-192|-512)?.png$|apple-icon.png$).*)",
  ],
};
