"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { AppLink } from "@/components/app-link";
import { PhoneIcon, TAB_ICONS } from "@/components/nav-icons";
import { locate, NAV_TABS, sectionHref } from "@/lib/navigation";

function useHere() {
  const pathname = usePathname();
  const params = useSearchParams();
  return { here: locate(pathname, params.get("view")), params: params.toString() };
}

/** The five tabs: in the header, or a bar at the bottom of a phone's screen (MS-123). */
export function PrimaryNav() {
  const { here } = useHere();
  return (
    <nav
      aria-label="Primary"
      className="flex flex-wrap gap-x-5 gap-y-1 text-sm max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:grid max-sm:grid-cols-5 max-sm:gap-0 max-sm:border-t max-sm:border-line max-sm:bg-canvas max-sm:pb-[env(safe-area-inset-bottom)]"
    >
      {NAV_TABS.map((tab) => {
        const current = here?.tab === tab ? here.tabCurrent : undefined;
        return (
          <AppLink
            key={tab.label}
            href={tab.href}
            scroll
            aria-current={current}
            className={`max-sm:flex max-sm:h-(--phone-tabs) max-sm:flex-col max-sm:items-center max-sm:justify-center max-sm:gap-0.5 max-sm:text-[0.6875rem] ${
              current ? "font-medium text-accent" : "text-fg hover:text-accent max-sm:text-muted"
            }`}
          >
            <PhoneIcon>{TAB_ICONS[tab.label]}</PhoneIcon>
            {tab.label}
          </AppLink>
        );
      })}
    </nav>
  );
}

/** The current tab's sections, on every page inside it. Nothing for single-page tabs. */
export function SectionTabs({ owner = false }: { owner?: boolean }) {
  const { here, params } = useHere();
  const strip = useRef<HTMLDivElement>(null);
  const at = here ? `${here.tab.label}|${here.section}` : "";
  // On a phone the sections are one line that scrolls: keep the current one in sight.
  useEffect(() => {
    const el = strip.current;
    const link = el?.querySelector<HTMLElement>("[aria-current]");
    if (el && link) el.scrollLeft = link.offsetLeft - (el.clientWidth - link.offsetWidth) / 2;
  }, [at, owner]);
  if (!here || here.tab.sections.length === 0) return null;
  const { tab, section, current } = here;
  return (
    <nav
      aria-label={`${tab.label} sections`}
      className="mx-auto max-w-7xl px-4 pt-3 text-sm max-sm:sticky max-sm:top-[calc(var(--phone-header)+env(safe-area-inset-top))] max-sm:z-20 max-sm:bg-canvas max-sm:px-0 max-sm:pt-0"
    >
      <div
        ref={strip}
        className="flex flex-wrap gap-x-5 border-b border-line max-sm:relative max-sm:flex-nowrap max-sm:overflow-x-auto max-sm:px-3 max-sm:[scrollbar-width:none]"
      >
        {tab.sections.map((s, i) =>
          s.ownerOnly && !owner ? null : (
            <AppLink
              key={s.label}
              href={sectionHref(s, tab.sections[section], params)}
              scroll
              aria-current={i === section ? current : undefined}
              className={`-mb-px border-b-2 py-2 max-sm:mb-0 max-sm:flex-none max-sm:py-3 ${
                i === section
                  ? "border-accent font-medium text-fg"
                  : "border-transparent text-muted hover:text-fg"
              }`}
            >
              {s.label}
            </AppLink>
          ),
        )}
      </div>
    </nav>
  );
}
