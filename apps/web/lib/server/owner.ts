import "server-only";
import { headers } from "next/headers";
import { isOwner, type Database } from "@marketscope/db";
import type { Auth } from "@/lib/auth-config";
import { getAuth } from "./auth";
import { getDb } from "./db";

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
  const session = await auth.api.getSession({ headers: requestHeaders });
  if (!session) return null;
  return (await isOwner(db, session.user.id)) ? session.user.id : null;
}

export async function currentOwnerId(): Promise<string | null> {
  const requestHeaders = await headers();
  return ownerId(getAuth(), getDb(), requestHeaders);
}
