import type { Metadata } from "next";
import { connection } from "next/server";
import { oddsView } from "@/lib/odds-filters";
import { BoardView } from "./board-view";
import { PriceView } from "./price-view";
import { ValueView } from "./value-view";

const TITLES = { board: "NFL Odds Board", price: "Best Price", value: "Value Finder" } as const;

export async function generateMetadata(props: PageProps<"/nfl">): Promise<Metadata> {
  const view = oddsView(await props.searchParams);
  return { title: TITLES[view] };
}

/**
 * One page, three views of the same games: every book side by side, the best price at each line
 * (ADR-111), and the owner's value finder (ADR-121), which checks `currentOwnerId()` itself. Each view
 * loads only what it shows.
 */
export default async function OddsPage(props: PageProps<"/nfl">) {
  await connection(); // always render per request: odds come from the live database
  const params = await props.searchParams;
  const view = oddsView(params);
  if (view === "value") return <ValueView params={params} />;
  return view === "price" ? <PriceView params={params} /> : <BoardView params={params} />;
}
