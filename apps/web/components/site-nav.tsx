"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { AppLink } from "@/components/app-link";
import { locate, NAV_TABS, sectionHref } from "@/lib/navigation";

function useHere() {
  const pathname = usePathname();
  const params = useSearchParams();
  return { here: locate(pathname, params.get("view")), params: params.toString() };
}

/** The five tabs. */
export function PrimaryNav() {
  const { here } = useHere();
  return (
    <nav aria-label="Primary" className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
      {NAV_TABS.map((tab) => {
        const current = here?.tab === tab ? here.tabCurrent : undefined;
        return (
          <AppLink
            key={tab.label}
            href={tab.href}
            aria-current={current}
            className={current ? "font-medium text-accent" : "text-fg hover:text-accent"}
          >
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
  if (!here || here.tab.sections.length === 0) return null;
  const { tab, section, current } = here;
  return (
    <nav aria-label={`${tab.label} sections`} className="mx-auto max-w-7xl px-4 pt-3 text-sm">
      <div className="flex flex-wrap gap-x-5 border-b border-line">
        {tab.sections.map((s, i) =>
          s.ownerOnly && !owner ? null : (
            <AppLink
              key={s.label}
              href={sectionHref(s, tab.sections[section], params)}
              aria-current={i === section ? current : undefined}
              className={`-mb-px border-b-2 py-2 ${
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
