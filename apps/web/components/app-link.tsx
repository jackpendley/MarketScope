"use client";

import NextLink from "next/link";
import { usePathname } from "next/navigation";
import type { ComponentProps } from "react";
import { staysOnPage } from "@/lib/same-page";

/**
 * Every link on the site. Next prefetches each link as it scrolls into view, and here every page is
 * rendered on demand: opening the players table alone started 250 requests in a minute. So pages load
 * when clicked, and their loading states answer the click (ADR-110). The five main tabs are no
 * exception: prefetching only those still cost nine requests per page load.
 *
 * A link that only changes the page's own settings (a sort, a filter, a view) leaves the reader where
 * they are; one to another page starts at its top (ADR-163). Pass `scroll` to choose otherwise.
 */
export function AppLink(props: ComponentProps<typeof NextLink>) {
  const pathname = usePathname();
  return <NextLink prefetch={false} scroll={!staysOnPage(props.href, pathname)} {...props} />;
}
