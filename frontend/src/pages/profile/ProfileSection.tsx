import ProfileField from './ProfileField'

interface ProfileSectionProps {
  title: string
  values: Record<string, unknown> | undefined
  onChange: (key: string, value: unknown) => void
}

export default function ProfileSection({ title, values, onChange }: ProfileSectionProps) {
  if (!values || Object.keys(values).length === 0) return null

  return (
    <div className="rounded-2xl border border-border bg-card p-5 shadow-sm">
      <div className="mb-4 border-b border-border pb-2 text-base font-extrabold">{title}</div>
      <div className="grid grid-cols-2 gap-x-7 gap-y-4">
        {Object.entries(values).map(([key, value]) => (
          <ProfileField key={key} label={key} value={value} onChange={(next) => onChange(key, next)} />
        ))}
      </div>
    </div>
  )
}
