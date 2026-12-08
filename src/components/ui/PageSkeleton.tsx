export function PageSkeleton({ rows = 4 }: { rows?: number }) {
  return <div role="status" aria-label="جارٍ التحميل" className="space-y-4 py-5 w-full">
    <span className="sr-only">جارٍ التحميل…</span>
    {Array.from({length: rows}, (_, i) => <div aria-hidden="true" key={i} className="motion-safe:animate-pulse rounded-2xl bg-sky-100/70 p-5 h-24"><div className="h-4 bg-sky-200/70 rounded w-2/3 mb-4"/><div className="h-3 bg-sky-200/50 rounded w-1/3"/></div>)}
  </div>;
}
