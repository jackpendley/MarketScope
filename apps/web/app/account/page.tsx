import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { listUserBooks } from "@marketscope/db";
import { MY_BOOK_OPTIONS } from "@marketscope/shared";
import { ChangePasswordForm } from "@/components/change-password-form";
import { SignOutButton } from "@/components/sign-out-button";
import { SESSION_DAYS } from "@/lib/auth-config";
import { formStatuses, STATUS_LABELS } from "@/lib/my-books";
import { getAuth } from "@/lib/server/auth";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { saveMyBooks } from "./actions";

export const metadata: Metadata = { title: "Account" };

export default async function AccountPage(props: PageProps<"/account">) {
  const { saved } = await props.searchParams;
  const requestHeaders = await headers(); // first: marks the page dynamic before any auth code runs
  const session = await getAuth().api.getSession({ headers: requestHeaders });
  if (!session) redirect("/login?next=/account");
  const user = session.user as typeof session.user & {
    username?: string;
    displayUsername?: string;
  };
  const owner = await currentOwnerId();
  const statuses = owner ? formStatuses(await listUserBooks(getDb(), owner)) : null;

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold tracking-tight">Account</h1>
      <section aria-labelledby="profile" className="space-y-2">
        <h2 id="profile" className="text-sm font-medium uppercase tracking-wide text-muted">
          Signed in as
        </h2>
        <dl className="grid max-w-md grid-cols-[8rem_1fr] gap-y-1 text-sm">
          <dt className="text-muted">Username</dt>
          <dd>{user.displayUsername ?? user.username ?? "–"}</dd>
          <dt className="text-muted">Email</dt>
          <dd>{user.email}</dd>
        </dl>
        <p className="text-xs text-subtle">
          You stay signed in for {SESSION_DAYS} days unless you sign out. <SignOutButton />
        </p>
      </section>
      {statuses && (
        <section aria-labelledby="my-books" className="space-y-3">
          <h2 id="my-books" className="text-sm font-medium uppercase tracking-wide text-muted">
            My books
          </h2>
          <p className="max-w-2xl text-sm text-muted">
            Books marked Registered make up the My books view on the Line Shop and the Portfolio.
            Only you can see this.
          </p>
          <form action={saveMyBooks} className="space-y-3">
            <div className="grid max-w-3xl gap-x-8 gap-y-2 sm:grid-cols-2">
              {MY_BOOK_OPTIONS.map((b) => (
                <label key={b.id} className="flex items-center justify-between gap-3 text-sm">
                  <span>
                    {b.displayName}
                    {!b.live && <span className="ml-2 text-xs text-subtle">no live prices</span>}
                  </span>
                  <select
                    // Remount after saving, so the select shows what was stored.
                    key={statuses[b.id]}
                    name={`book:${b.id}`}
                    defaultValue={statuses[b.id]}
                    className="rounded border border-line bg-canvas px-2 py-1 text-fg"
                  >
                    {Object.entries(STATUS_LABELS).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <button
              type="submit"
              className="rounded bg-accent px-3 py-1 text-sm font-medium text-canvas hover:bg-accent/90"
            >
              Save my books
            </button>
            {saved === "books" && (
              <span role="status" className="ml-3 text-sm text-best">
                ✓ Saved
              </span>
            )}
          </form>
        </section>
      )}
      <section aria-labelledby="password" className="space-y-3">
        <h2 id="password" className="text-sm font-medium uppercase tracking-wide text-muted">
          Change password
        </h2>
        <ChangePasswordForm />
      </section>
    </div>
  );
}
