import "server-only";
import { cache } from "react";
import { isOwner, type Database } from "@marketscope/db";
import type { Auth } from "@/lib/auth-config";
import { getDb } from "./db";
import { currentSession } from "./session";

/**
 * The signed-in owner's user id, or null (ADR-108). The role is read from the database on every call,
 * not from the session cookie, so removing it takes effect at once. Every page, action and query with
 * personal data must call this itself: hiding a link is not access control.
 */
export async function ownerId(
  auth: Auth,
  db: Database,
  requestHeaders: Headers,
): Promise<string | null> {
  return ownerOf(db, await auth.api.getSession({ headers: requestHeaders }));
}

async function ownerOf(db: Database, session: { user: { id: string } } | null) {
  if (!session) return null;
  return (await isOwner(db, session.user.id)) ? session.user.id : null;
}

/** Looked up once per page render, however many components ask. */
export const currentOwnerId = cache(async (): Promise<string | null> =>
  ownerOf(getDb(), await currentSession()),
);
