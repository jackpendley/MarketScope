// The owner's books. Pure: parsing and defaults, no I/O.

import { USER_BOOK_STATUSES, type UserBookStatus } from "@marketscope/db";
import { BOARD_BOOKS, MY_BOOK_OPTIONS } from "@marketscope/shared";

export const STATUS_LABELS: Readonly<Record<UserBookStatus | "available", string>> = {
  registered: "Registered",
  available: "Not registered",
  limited: "Limited",
  not_interested: "Not interested",
};

/** Books to shop at: the registered ones, or the five board books until any have been marked. */
export function myBookIds(marked: Readonly<Record<string, UserBookStatus>>): string[] {
  if (Object.keys(marked).length === 0) return BOARD_BOOKS.map((b) => b.id);
  return MY_BOOK_OPTIONS.map((b) => b.id).filter((id) => marked[id] === "registered");
}

/** What the form should show: saved statuses, or the same default as myBookIds. */
export function formStatuses(
  marked: Readonly<Record<string, UserBookStatus>>,
): Record<string, UserBookStatus | "available"> {
  const mine = new Set(myBookIds(marked));
  return Object.fromEntries(
    MY_BOOK_OPTIONS.map((b) => [
      b.id,
      marked[b.id] ?? (mine.has(b.id) ? "registered" : "available"),
    ]),
  );
}

/** Known books with a real status; anything else in the form is ignored. */
export function parseBookForm(form: FormData): Record<string, UserBookStatus> {
  const out: Record<string, UserBookStatus> = {};
  for (const { id } of MY_BOOK_OPTIONS) {
    const status = USER_BOOK_STATUSES.find((s) => s === form.get(`book:${id}`));
    if (status) out[id] = status;
  }
  return out;
}
