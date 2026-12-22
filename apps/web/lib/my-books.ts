// The owner's books. Pure: parsing and defaults, no I/O.

import { USER_BOOK_STATUSES, type UserBookStatus } from "@marketscope/db";
import { MY_BOOK_OPTIONS, myBookIds } from "@marketscope/shared";

export { myBookIds };

export const STATUS_LABELS: Readonly<Record<UserBookStatus | "available", string>> = {
  registered: "Registered",
  available: "Not registered",
  limited: "Limited",
  not_interested: "Not interested",
};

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
