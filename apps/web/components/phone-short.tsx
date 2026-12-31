/** Text with a shorter form for phones. Screen readers get the full text at every size.
 * The two class names let phone.css do the same on a sideways phone (phone-side).
 * From 640 to 1023 px `tablet` keeps the short form ("abbr") or cuts a team to its nickname. */
export function PhoneShort({
  full,
  short,
  tablet,
}: {
  full: string;
  short: string;
  tablet?: "abbr" | "nickname";
}) {
  if (full === short) return full;
  const abbr = tablet === "abbr";
  return (
    <>
      <span className={`phone-full ${abbr ? "max-lg:sr-only" : "max-sm:sr-only"}`}>
        {tablet === "nickname" ? <TabletShort full={full} /> : full}
      </span>
      <span aria-hidden className={`phone-abbr ${abbr ? "lg:hidden" : "sm:hidden"}`}>
        {short}
      </span>
    </>
  );
}

/** A team's full name, or just its nickname on a tablet (640 to 1023 px), where a table is short of room. */
export function TabletShort({ full }: { full: string }) {
  const at = full.lastIndexOf(" ") + 1;
  if (at === 0) return full;
  return (
    <>
      <span className="sm:max-lg:sr-only">{full.slice(0, at)}</span>
      {full.slice(at)}
    </>
  );
}

const BOOKS: Record<string, string> = {
  draftkings: "DK",
  fanduel: "FD",
  betmgm: "MGM",
  caesars: "CZR",
  hardrock: "HR",
};

/** A column's sportsbook, short enough on a phone for all five board books to fit. */
export function BookName({ id, name }: { id: string; name: string }) {
  return <PhoneShort full={name} short={BOOKS[id] ?? name} />;
}

/** "Miami Dolphins @ Buffalo Bills, Sat, 10:59 AM MST", just nicknames on a tablet. The time never splits. */
export function GameAndTime({ away, home, time }: { away: string; home: string; time: string }) {
  return (
    <>
      <TabletShort full={away} /> @ <TabletShort full={home} />,{" "}
      <span className="whitespace-nowrap">{time}</span>
    </>
  );
}
