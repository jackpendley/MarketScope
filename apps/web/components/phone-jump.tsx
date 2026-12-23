/** Links to a long page's sections, for phones only. */
export function PhoneJump({ links }: { links: readonly (readonly [id: string, label: string])[] }) {
  return (
    <nav aria-label="On this page" className="phone-strip flex gap-2 text-sm sm:hidden">
      {links.map(([id, label]) => (
        <a key={id} href={`#${id}`} className="border border-line text-muted">
          {label}
        </a>
      ))}
    </nav>
  );
}
