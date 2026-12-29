// The site's five tabs and the sections inside them (MS-099, ADR-111). The header, the section bar and
// the footer all read this, so a page is added in one place.

export interface NavSection {
  label: string;
  href: string;
  /** Pages below or beside `href` that belong to this section, e.g. one player under Players. */
  also?: RegExp;
  /** Search params to carry along from the section being left. */
  keep?: readonly string[];
  /** Listed only for the owner. The page still checks for itself: a hidden link isn't access control. */
  ownerOnly?: boolean;
}

export interface NavTab {
  label: string;
  /** Empty when the tab is a single page. */
  sections: readonly NavSection[];
  href: string;
  also?: RegExp;
}

/** The odds views show the same games, so switching view keeps the filters they share. */
const ODDS_FILTERS = ["q", "market", "days"] as const;

/** Where the site opens: the site's name, the Home Screen app and a plain sign-in all lead here (ADR-175). */
export const HOME = "/ratings";

/** In the order shown. Odds is third, so it is the middle button of a phone's tab bar. */
export const NAV_TABS: readonly NavTab[] = [
  {
    label: "Ratings",
    href: "/ratings",
    sections: [
      { label: "Ratings", href: "/ratings", also: /^\/teams\// },
      { label: "Projections", href: "/projections" },
      { label: "Players", href: "/players", also: /^\/players\/(?!stats$)/ },
      { label: "Player stats", href: "/players/stats" },
    ],
  },
  { label: "Matchups", href: "/matchups", also: /^\/matchups\//, sections: [] },
  {
    label: "Odds",
    href: "/nfl",
    sections: [
      { label: "Board", href: "/nfl", also: /^\/nfl\/games\/[^/]+$/, keep: ODDS_FILTERS },
      { label: "Best price", href: "/nfl?view=price", keep: ODDS_FILTERS },
      { label: "Value finder", href: "/nfl?view=value", keep: ODDS_FILTERS, ownerOnly: true },
      { label: "Replay", href: "/replay", also: /^\/nfl\/games\/[^/]+\/history$/ },
    ],
  },
  {
    label: "Portfolio",
    href: "/portfolio",
    sections: [
      { label: "Systems", href: "/portfolio", also: /^\/portfolio\/systems\// },
      { label: "Benchmarks", href: "/portfolio/benchmarks" },
      { label: "My bets", href: "/portfolio/bets", ownerOnly: true },
      { label: "Bonuses", href: "/portfolio/bonuses", ownerOnly: true },
    ],
  },
  {
    label: "Research",
    href: "/research",
    sections: [
      { label: "Studies", href: "/research" },
      { label: "Systems", href: "/systems" },
      { label: "Signals", href: "/signals" },
      { label: "ML Lab", href: "/ml-lab" },
      { label: "Methods", href: "/methods" },
      { label: "Scorecard", href: "/model" },
    ],
  },
];

export const FOOTER_LINKS = [{ label: "Data coverage", href: "/data" }] as const;

/** "page" for the page itself, "true" for a page inside it (the values of `aria-current`). */
export type Current = "page" | "true" | undefined;

function matches(item: { href: string; also?: RegExp }, pathname: string, view: string | null) {
  const [path, query] = item.href.split("?");
  if (path === pathname && new URLSearchParams(query).get("view") === view) return "page";
  return item.also?.test(pathname) ? "true" : undefined;
}

/** Which tab and section a page belongs to. `view` is the odds page's `view` search param. */
export function locate(pathname: string, view: string | null) {
  const wanted = pathname === "/nfl" && (view === "price" || view === "value") ? view : null;
  for (const tab of NAV_TABS) {
    const section = tab.sections.findIndex((s) => matches(s, pathname, wanted));
    if (section >= 0) {
      const current = matches(tab.sections[section]!, pathname, wanted);
      return { tab, section, tabCurrent: section === 0 ? current : "true", current } as const;
    }
    const own = matches(tab, pathname, wanted);
    if (own) return { tab, section: -1, tabCurrent: own, current: undefined } as const;
  }
  return null;
}

/** A section's address, with the params it keeps from the current page. */
export function sectionHref(target: NavSection, from: NavSection | undefined, params: string) {
  const [path, query] = target.href.split("?");
  const next = new URLSearchParams(query);
  if (target.keep && from?.keep) {
    const current = new URLSearchParams(params);
    for (const key of target.keep) {
      const value = current.get(key);
      if (value) next.set(key, value);
    }
  }
  const qs = next.toString();
  return qs ? `${path}?${qs}` : path!;
}
