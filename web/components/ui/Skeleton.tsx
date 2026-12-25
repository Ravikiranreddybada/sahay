/** Grey lines in the shape of the coming content. The label tells a screen reader what loads. */
export function Skeleton({ label, lines = 6 }: { label: string; lines?: number }) {
  return (
    <div className="skeleton">
      <span className="sr-only">{label}</span>
      {Array.from({ length: lines }, (_, i) => <i key={i} aria-hidden />)}
    </div>
  );
}
