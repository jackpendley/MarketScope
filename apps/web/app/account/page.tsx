import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getBankroll, listUserBooks } from "@marketscope/db";
import { BET_SIZE, MY_BOOK_OPTIONS, SAME_ODDS } from "@marketscope/shared";
import { ChangePasswordForm } from "@/components/change-password-form";
import { PhoneAlerts } from "@/components/phone-alerts";
import { SaveForm } from "@/components/save-form";
import { SignOutButton } from "@/components/sign-out-button";
import { SESSION_DAYS } from "@/lib/auth-config";
import { formStatuses, STATUS_LABELS } from "@/lib/my-books";
import { currentSession } from "@/lib/server/session";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { viewerZone } from "@/lib/server/zone";
import { zoneName } from "@/lib/time";
import { saveBankroll, saveMyBooks } from "./actions";

export const metadata: Metadata = { title: "Account" };

export default async function AccountPage() {
  const session = await currentSession();
  const zone = await viewerZone();
  const now = new Date();
  if (!session) redirect("/login?next=/account");
  const user = session.user as typeof session.user & {
    username?: string;
    displayUsername?: string;
  };
  const owner = await currentOwnerId();
  const [statuses, bankroll] = owner
    ? await Promise.all([
        listUserBooks(getDb(), owner).then(formStatuses),
        getBankroll(getDb(), owner),
      ])
    : [null, null];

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
          You stay signed in for {SESSION_DAYS} days unless you sign out.{" "}
          <SignOutButton className="max-sm:hidden" />
        </p>
        <SignOutButton className="phone-button border border-line sm:hidden" />
      </section>
      {owner && (
        <section aria-labelledby="bankroll" className="space-y-3">
          <h2 id="bankroll" className="text-sm font-medium uppercase tracking-wide text-muted">
            Bankroll
          </h2>
          <p className="max-w-2xl text-sm text-muted">
            Money set aside for betting that you can afford to lose. Each suggested price then shows
            a bet size, never more than {100 * BET_SIZE.maxShare}% of it. Update it about once a
            week. Only you can see this.
          </p>
          <SaveForm action={saveBankroll} className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-2">
              <span>$</span>
              <span className="sr-only">Bankroll in dollars</span>
              <input
                key={bankroll}
                name="bankroll"
                inputMode="numeric"
                autoComplete="off"
                placeholder="10,000"
                defaultValue={bankroll?.toLocaleString("en-US") ?? ""}
                className="w-32 rounded border border-line bg-canvas px-2 py-1 text-fg"
              />
            </label>
            <button
              type="submit"
              className="rounded bg-accent px-3 py-1 text-sm font-medium text-canvas hover:bg-accent/90 phone-button"
            >
              Save bankroll
            </button>
          </SaveForm>
        </section>
      )}
      {statuses && (
        <section aria-labelledby="my-books" className="space-y-3">
          <h2 id="my-books" className="text-sm font-medium uppercase tracking-wide text-muted">
            My books
          </h2>
          <p className="max-w-2xl text-sm text-muted">
            Books marked Registered make up the My books filter on Best price and the Portfolio.
            Only you can see this.
          </p>
          <SaveForm action={saveMyBooks} className="space-y-3">
            <div className="grid max-w-3xl gap-x-8 gap-y-2 sm:grid-cols-2">
              {MY_BOOK_OPTIONS.map((b) => (
                <label key={b.id} className="flex items-center justify-between gap-3 text-sm">
                  <span>
                    {b.displayName}
                    {!b.live && (
                      <span className="ml-2 text-xs text-subtle">
                        {SAME_ODDS[b.id] ? "same odds as Bally Bet" : "no live prices"}
                      </span>
                    )}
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
              className="rounded bg-accent px-3 py-1 text-sm font-medium text-canvas hover:bg-accent/90 phone-button"
            >
              Save my books
            </button>
          </SaveForm>
        </section>
      )}
      {owner && (
        <section aria-labelledby="alerts" className="space-y-3">
          <h2 id="alerts" className="text-sm font-medium uppercase tracking-wide text-muted">
            Price alerts
          </h2>
          <p className="max-w-2xl text-sm text-muted">
            A notification the moment one of your books has a price we predict is worth 1% or more,
            in the last 3 days before kickoff. Expect about six a week. None from midnight to 4 am
            where you last opened the site ({zoneName(zone, now.getTime())} now); a price still
            there at 4 is sent then.
          </p>
          {process.env.VAPID_PUBLIC_KEY ? (
            <PhoneAlerts publicKey={process.env.VAPID_PUBLIC_KEY} />
          ) : (
            <p className="text-sm">Not set up on this server yet.</p>
          )}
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
