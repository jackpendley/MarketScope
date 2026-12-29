/** Text with a shorter form for phones. Screen readers get the full text at every size.
 * The two class names let phone.css do the same on a sideways phone (phone-side). */
export function PhoneShort({ full, short }: { full: string; short: string }) {
  if (full === short) return full;
  return (
    <>
      <span className="phone-full max-sm:sr-only">{full}</span>
      <span aria-hidden className="phone-abbr sm:hidden">
        {short}
      </span>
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
