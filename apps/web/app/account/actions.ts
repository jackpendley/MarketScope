"use server";

import { redirect } from "next/navigation";
import { replaceUserBooks } from "@marketscope/db";
import { parseBookForm } from "@/lib/my-books";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";

export async function saveMyBooks(form: FormData): Promise<void> {
  const owner = await currentOwnerId();
  if (!owner) throw new Error("Not allowed.");
  await replaceUserBooks(getDb(), owner, parseBookForm(form));
  redirect("/account?saved=books#my-books"); // both pages render per request, so nothing to revalidate
}
