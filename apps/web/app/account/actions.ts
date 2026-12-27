"use server";

import { revalidatePath } from "next/cache";
import { deletePushSubscriptions, replaceUserBooks, savePushSubscription } from "@marketscope/db";
import type { SaveResult } from "@/components/save-form";
import { parseBookForm } from "@/lib/my-books";
import { pushSubscriptionSchema } from "@/lib/push-form";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";

export async function saveMyBooks(form: FormData): Promise<SaveResult> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  await replaceUserBooks(getDb(), owner, parseBookForm(form));
  revalidatePath("/account");
  return {};
}

/** Called by the browser component, so the argument is untrusted. */
export async function savePhoneAlerts(subscription: unknown): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  const { endpoint, keys } = pushSubscriptionSchema.parse(subscription);
  await savePushSubscription(getDb(), owner, { endpoint, ...keys });
}

export async function removePhoneAlerts(endpoint: unknown): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  if (typeof endpoint === "string") await deletePushSubscriptions(getDb(), [endpoint], owner);
}
