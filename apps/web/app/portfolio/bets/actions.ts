"use server";

import { revalidatePath } from "next/cache";
import { addUserBet, deleteUserBet, listGamesBetween, setPropResult } from "@marketscope/db";
import type { SaveResult } from "@/components/save-form";
import { BET_ERRORS, parseBetForm, PROP_RESULTS } from "@/lib/bets-view";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { bettingWindow } from "./window";

export async function addBet(form: FormData): Promise<SaveResult> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const parsed = parseBetForm(form);
  if ("error" in parsed) return { error: BET_ERRORS[parsed.error] };
  const { from, to } = bettingWindow(new Date());
  const games = await listGamesBetween(getDb(), from, to);
  if (!games.some((g) => g.gameId === parsed.bet.gameId)) return { error: BET_ERRORS.game };
  await addUserBet(getDb(), owner, parsed.bet);
  revalidatePath("/portfolio/bets");
  return {};
}

export async function removeBet(form: FormData): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const id = Number(form.get("id"));
  if (Number.isSafeInteger(id) && id > 0) await deleteUserBet(getDb(), owner, id);
  revalidatePath("/portfolio/bets");
}

export async function savePropResult(form: FormData): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const id = Number(form.get("id"));
  const result = PROP_RESULTS.find((r) => r === form.get("result")) ?? null;
  if (Number.isSafeInteger(id) && id > 0) await setPropResult(getDb(), owner, id, result);
  revalidatePath("/portfolio/bets");
}
