import type { Metadata } from "next";
import { Suspense } from "react";
import { AppLink as Link } from "@/components/app-link";
import { SignOutButton } from "@/components/sign-out-button";
import { PrimaryNav, SectionTabs } from "@/components/site-nav";
import { FOOTER_LINKS } from "@/lib/navigation";
import { currentOwnerId } from "@/lib/server/owner";
import { currentSession } from "@/lib/server/session";
import "./globals.css";

/**
 * No page needs more than a few seconds, and queries give up after 10 (ADR-110). Without this a
 * stuck request would hold its server instance for Vercel's default of 300 seconds.
 */
export const maxDuration = 30;

export const metadata: Metadata = {
  title: { default: "MarketScope", template: "%s · MarketScope" },
  description: "NFL sportsbook market intelligence: compare, replay, investigate, test.",
};

async function OwnerSectionTabs() {
  // If the database is down the page says so itself; the bar just stays as it was.
  const owner = await currentOwnerId().catch(() => null);
  return <SectionTabs owner={owner !== null} />;
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // The proxy already requires a session for every page except /login; here it only decides
  // whether to show the navigation and who is signed in.
  const session = await currentSession();
  const user = session?.user as
    { username?: string; displayUsername?: string; email: string } | undefined;
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-2 focus:z-50 focus:rounded focus:bg-surface-raised focus:px-3 focus:py-2 focus:text-fg"
        >
          Skip to main content
        </a>
        {user && (
          <header className="border-b border-line bg-surface">
            <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-8 gap-y-2 px-4 py-3">
              <Link href="/nfl" className="font-semibold tracking-tight">
                Market<span className="text-accent">Scope</span>
              </Link>
              <PrimaryNav />
              <div className="ml-auto flex items-center gap-4 text-sm">
                <Link href="/account" className="text-fg hover:text-accent">
                  {user.displayUsername ?? user.username ?? user.email}
                </Link>
                <SignOutButton />
              </div>
            </div>
          </header>
        )}
        {user && (
          // The owner lookup must not hold up the page: the bar shows first, then gains its extra tab.
          <Suspense fallback={<SectionTabs />}>
            <OwnerSectionTabs />
          </Suspense>
        )}
        <main id="main" tabIndex={-1} className="mx-auto max-w-7xl px-4 py-6 outline-none">
          {children}
        </main>
        <footer className="mx-auto max-w-7xl space-y-1 px-4 pb-8 pt-4 text-xs text-subtle">
          {user && (
            <nav aria-label="Footer" className="pb-1">
              {FOOTER_LINKS.map((l) => (
                <Link key={l.href} href={l.href} className="underline hover:text-muted">
                  {l.label}
                </Link>
              ))}
            </nav>
          )}
          <p>
            MarketScope is an analytics and education project. It is not betting advice and does not
            take or place wagers. Odds are periodic snapshots from The Odds API (history before
            2026-10-16 is derived from OddsPapi line-move data) and may be outdated; confirm prices
            with the sportsbook. Sportsbook names identify data sources only; MarketScope is not
            affiliated with or endorsed by any sportsbook.
          </p>
          <p>
            Football data: schedules, results, play-by-play, injury reports and snap counts (Pro
            Football Reference) via{" "}
            <a href="https://github.com/nflverse" className="underline hover:text-muted">
              nflverse
            </a>{" "}
            (CC-BY 4.0). Weather forecasts by{" "}
            <a href="https://open-meteo.com/" className="underline hover:text-muted">
              Open-Meteo
            </a>{" "}
            (CC-BY 4.0). Coaching staff from Wikipedia and cited news reports. Player values derived
            from FTN Data via nflverse lineups (CC-BY-SA 4.0) are published under CC-BY-SA 4.0.
            Injury news notes from ESPN and depth charts from Sleeper, attributed where shown.
          </p>
          <p>
            Gamble responsibly. 21+ where legal. If you or someone you know has a gambling problem,
            call 1-800-GAMBLER.
          </p>
        </footer>
      </body>
    </html>
  );
}
