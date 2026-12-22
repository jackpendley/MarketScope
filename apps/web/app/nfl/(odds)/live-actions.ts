"use server";

import { revalidatePath } from "next/cache";
import { markPriceAlert } from "@marketscope/db";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";

/** The owner says whether the book's app still had the price. This measures how late our feed is. */
export async function markAlert(form: FormData): Promise<void> {
  if (!(await currentOwnerId())) throw new Error("Not allowed.");
  const id = Number(form.get("id"));
  const seen = form.get("seen");
  if (Number.isSafeInteger(id) && id > 0 && (seen === "there" || seen === "gone"))
    await markPriceAlert(getDb(), id, seen);
  // Not a redirect to #live: the router treats that as a scroll and keeps showing the old answer.
  revalidatePath("/nfl");
}
