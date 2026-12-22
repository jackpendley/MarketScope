import NextLink from "next/link";
import type { ComponentProps } from "react";

/**
 * Every link on the site. Next prefetches each link as it scrolls into view, and here every page is
 * rendered on demand: opening the players table alone started 250 requests in a minute. So pages load
 * when clicked, and their loading states answer the click (ADR-110). The five main tabs are no
 * exception: prefetching only those still cost nine requests per page load.
 */
export function AppLink(props: ComponentProps<typeof NextLink>) {
  return <NextLink prefetch={false} {...props} />;
}
