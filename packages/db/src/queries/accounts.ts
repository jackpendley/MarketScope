// Site accounts (MS-038): the few queries the account CLI needs. Sign-in, sessions and password
// changes go through Better Auth, which reads and writes these tables itself.

import { and, eq, isNull, ne, or, sql } from "drizzle-orm";
import type { Database } from "../client";
import {
  authSessions,
  authUsers,
  userBankrolls,
  userBooks,
  type AccountRole,
  type UserBookStatus,
} from "../schema";

export type AccountRow = {
  username: string | null;
  email: string;
  role: AccountRole;
  createdAt: Date;
  activeSessions: number;
};

export async function listAccounts(db: Database): Promise<AccountRow[]> {
  return db
    .select({
      username: authUsers.displayUsername,
      email: authUsers.email,
      role: authUsers.role,
      createdAt: authUsers.createdAt,
      activeSessions: sql<number>`(SELECT count(*)::int FROM auth_sessions s WHERE s.user_id = ${authUsers.id} AND s.expires_at > now())`,
    })
    .from(authUsers)
    .orderBy(authUsers.createdAt);
}

/** The account with this username or email (case-insensitive), or null. */
export async function findAccount(
  db: Database,
  who: string,
): Promise<{ id: string; username: string | null } | null> {
  const key = who.trim().toLowerCase();
  const [u] = await db
    .select({ id: authUsers.id, username: authUsers.username })
    .from(authUsers)
    .where(or(eq(authUsers.username, key), eq(authUsers.email, key)));
  return u ?? null;
}

/** Delete every session of a user; returns how many were removed. */
export async function deleteAccountSessions(db: Database, userId: string): Promise<number> {
  const gone = await db
    .delete(authSessions)
    .where(eq(authSessions.userId, userId))
    .returning({ id: authSessions.id });
  return gone.length;
}

/** Is this account the owner, as stored now (never from a cached session)? */
export async function isOwner(db: Database, userId: string): Promise<boolean> {
  const [u] = await db
    .select({ id: authUsers.id })
    .from(authUsers)
    .where(and(eq(authUsers.id, userId), eq(authUsers.role, "owner")));
  return u !== undefined;
}

export async function setAccountRole(
  db: Database,
  userId: string,
  role: AccountRole,
): Promise<void> {
  await db.update(authUsers).set({ role }).where(eq(authUsers.id, userId));
}

/** The zone the owner's browser reported (ADR-180). Writes nothing when it is already stored. */
export async function saveTimeZone(db: Database, userId: string, zone: string): Promise<void> {
  await db
    .update(authUsers)
    .set({ timeZone: zone })
    .where(
      and(eq(authUsers.id, userId), or(isNull(authUsers.timeZone), ne(authUsers.timeZone, zone))),
    );
}

/** Book id → status, for the books this account has marked. */
export async function listUserBooks(
  db: Database,
  userId: string,
): Promise<Record<string, UserBookStatus>> {
  const rows = await db
    .select({ bookId: userBooks.bookId, status: userBooks.status })
    .from(userBooks)
    .where(eq(userBooks.userId, userId));
  return Object.fromEntries(rows.map((r) => [r.bookId, r.status]));
}

/** Replace this account's marked books with exactly these. */
export async function replaceUserBooks(
  db: Database,
  userId: string,
  books: Readonly<Record<string, UserBookStatus>>,
): Promise<void> {
  await db.transaction(async (tx) => {
    await tx.delete(userBooks).where(eq(userBooks.userId, userId));
    const rows = Object.entries(books).map(([bookId, status]) => ({ userId, bookId, status }));
    if (rows.length > 0) await tx.insert(userBooks).values(rows);
  });
}

/** What the owner says they have to bet with, or null until they enter it (ADR-178). */
export async function getBankroll(db: Database, userId: string): Promise<number | null> {
  const [row] = await db
    .select({ dollars: userBankrolls.dollars })
    .from(userBankrolls)
    .where(eq(userBankrolls.userId, userId));
  return row?.dollars ?? null;
}

/** Null forgets it. */
export async function setBankroll(
  db: Database,
  userId: string,
  dollars: number | null,
): Promise<void> {
  if (dollars === null) {
    await db.delete(userBankrolls).where(eq(userBankrolls.userId, userId));
    return;
  }
  await db
    .insert(userBankrolls)
    .values({ userId, dollars })
    .onConflictDoUpdate({
      target: userBankrolls.userId,
      set: { dollars, updatedAt: new Date() },
    });
}
