export default function PlaceholderPage({ title }: { title: string }) {
  return (
    <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-border bg-card text-text-secondary">
      {title} — coming in a later phase
    </div>
  )
}
