/** Shown while a page's data loads, so a click answers at once. */
export function PageLoading({ title }: { title: string }) {
  return (
    <div role="status" className="space-y-5">
      <p className="text-xl font-semibold tracking-tight">{title}</p>
      <span className="sr-only">Loading</span>
      <div aria-hidden className="animate-pulse space-y-3 motion-reduce:animate-none">
        <div className="h-9 rounded-lg bg-surface" />
        {Array.from({ length: 8 }, (_, i) => (
          <div key={i} className="h-12 rounded-lg border border-line bg-surface" />
        ))}
      </div>
    </div>
  );
}
