"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { addUserBet, deleteUserBet, listGamesBetween, setPropResult } from "@marketscope/db";
import { parseBetForm, PROP_RESULTS } from "@/lib/bets-view";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { bettingWindow } from "./window";

export async function addBet(form: FormData): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const parsed = parseBetForm(form);
  if ("error" in parsed) redirect(`/portfolio/bets?error=${parsed.error}#add`);
  const { from, to } = bettingWindow(new Date());
  const games = await listGamesBetween(getDb(), from, to);
  if (!games.some((g) => g.gameId === parsed.bet.gameId))
    redirect("/portfolio/bets?error=game#add");
  await addUserBet(getDb(), owner, parsed.bet);
  redirect("/portfolio/bets?saved=1#add");
}

export async function removeBet(form: FormData): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const id = Number(form.get("id"));
  if (Number.isSafeInteger(id) && id > 0) await deleteUserBet(getDb(), owner, id);
  // The result form lands on this same path, so without this the browser would keep the old list.
  revalidatePath("/portfolio/bets");
  redirect("/portfolio/bets");
}

export async function savePropResult(form: FormData): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const id = Number(form.get("id"));
  const result = PROP_RESULTS.find((r) => r === form.get("result")) ?? null;
  if (Number.isSafeInteger(id) && id > 0) await setPropResult(getDb(), owner, id, result);
  revalidatePath("/portfolio/bets");
  redirect("/portfolio/bets#bets");
}
