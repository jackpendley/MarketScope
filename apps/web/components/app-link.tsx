import NextLink from "next/link";
import type { ComponentProps } from "react";

/**
 * Every link on the site. Next prefetches each link as it scrolls into view, and here every page is
 * rendered on demand: opening the players table alone started 250 requests in a minute. So pages load
 * when clicked, unless a link opts back in with `prefetch="auto"` (ADR-110).
 */
export function AppLink(props: ComponentProps<typeof NextLink>) {
  return <NextLink prefetch={false} {...props} />;
}
