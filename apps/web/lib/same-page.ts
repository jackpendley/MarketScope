/**
 * Whether a link only changes the current page's search params. A link with a #section doesn't count:
 * it asks to be taken there.
 */
export function staysOnPage(
  href: string | { pathname?: string | null },
  pathname: string,
): boolean {
  if (typeof href !== "string" || href.includes("#")) return false;
  return href.split("?")[0] === pathname;
}
