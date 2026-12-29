"use server";

import { revalidatePath } from "next/cache";
import { correctUserBoost, deleteUserBoost, saveUserBoosts } from "@marketscope/db";
import { boostSchema } from "@marketscope/shared";
import { z } from "zod";
import type { SaveResult } from "@/components/save-form";
import { matchKey, parseBoostForm } from "@/lib/boosts-view";
import { readerConfigured } from "@/lib/server/boost-reader";
import {
  checkBoostPrices,
  readBoosts,
  savedBoosts,
  type CheckResult,
  type ScreenshotResult,
} from "@/lib/server/boosts";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { MAX_JPEG_BYTES } from "@/lib/shrink-image";

// Every action checks the owner itself: these are public addresses, whatever the page shows (ADR-108).
async function requireOwner(): Promise<string> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  return owner;
}

const isZone = (zone: string) => {
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: zone });
    return true;
  } catch {
    return false;
  }
};

/** Called by the browser component with one picture, so everything in it is untrusted. */
export async function readBoostScreenshot(form: FormData): Promise<ScreenshotResult> {
  const owner = await requireOwner();
  if (!readerConfigured()) return { ok: false, error: "Reading screenshots isn't set up yet." };
  const image = form.get("image");
  const zone = String(form.get("zone"));
  if (!(image instanceof File) || image.size > MAX_JPEG_BYTES || !zone || !isZone(zone))
    return { ok: false, error: "That picture can't be used." };
  const jpeg = new Uint8Array(await image.arrayBuffer());
  if (jpeg[0] !== 0xff || jpeg[1] !== 0xd8)
    return { ok: false, error: "That picture can't be used." };
  const result = await readBoosts(getDb(), owner, jpeg, { zone, now: new Date() });
  revalidatePath("/portfolio/bonuses"); // the count of screenshots left
  return result;
}

const toSave = z
  .array(z.object({ read: boostSchema, terms: boostSchema, copy: z.number().int().min(1).max(50) }))
  .min(1)
  .max(100);

/** Called by the browser component with the list it shows. */
export async function saveBoosts(boosts: unknown): Promise<SaveResult> {
  const owner = await requireOwner();
  const parsed = toSave.safeParse(boosts);
  if (!parsed.success) return { error: "Check the boosts' values." };
  const rows = new Map(
    parsed.data.map(({ read, terms, copy }) => {
      const key = matchKey(read, copy);
      return [key, { matchKey: key, asRead: read, terms }];
    }),
  );
  await saveUserBoosts(getDb(), owner, [...rows.values()]);
  revalidatePath("/portfolio/bonuses");
  return {};
}

export async function correctBoost(form: FormData): Promise<SaveResult> {
  const owner = await requireOwner();
  const id = Number(form.get("id"));
  const saved = (await savedBoosts(getDb(), owner)).find((b) => b.id === id);
  if (!saved) return { error: "That boost is gone. Reload the page." };
  const parsed = parseBoostForm(form, saved.terms);
  if ("error" in parsed) return parsed;
  await correctUserBoost(getDb(), owner, id, parsed.boost);
  revalidatePath("/portfolio/bonuses");
  return {};
}

export async function removeBoost(form: FormData): Promise<void> {
  const owner = await requireOwner();
  const id = Number(form.get("id"));
  if (Number.isSafeInteger(id) && id > 0) await deleteUserBoost(getDb(), owner, id);
  revalidatePath("/portfolio/bonuses");
}

export async function checkPrices(form: FormData): Promise<CheckResult> {
  const owner = await requireOwner();
  const result = await checkBoostPrices(getDb(), owner, {
    yardage: form.get("yardage") === "on",
    now: new Date(),
  });
  revalidatePath("/portfolio/bonuses");
  return result;
}
