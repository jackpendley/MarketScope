import type { Metadata } from "next";
import { connection } from "next/server";
import { oddsView } from "@/lib/odds-filters";
import { BoardView } from "./board-view";
import { PriceView } from "./price-view";

export async function generateMetadata(props: PageProps<"/nfl">): Promise<Metadata> {
  const view = oddsView(await props.searchParams);
  return { title: view === "price" ? "Best Price" : "NFL Odds Board" };
}

/**
 * One page, two views of the same games: every book side by side, or the best price at each line
 * (ADR-111). Each view loads only what it shows. MS-095's owner-only view belongs here as a third:
 * add it to `OddsView` and lib/navigation.ts, and check `currentOwnerId()` in the view itself.
 */
export default async function OddsPage(props: PageProps<"/nfl">) {
  await connection(); // always render per request: odds come from the live database
  const params = await props.searchParams;
  return oddsView(params) === "price" ? (
    <PriceView params={params} />
  ) : (
    <BoardView params={params} />
  );
}
