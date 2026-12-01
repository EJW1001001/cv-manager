import { useProfileEditor } from '../../api/profile'
import { moveItem } from '../../types/profile'
import ProfileSection from './ProfileSection'

export default function ProfilePage() {
  const { sections, isLoading, error, status, save, retry } = useProfileEditor()

  if (isLoading) {
    return <div className="text-text-secondary">Loading profile…</div>
  }

  if (!sections) {
    return error ? (
      <div className="text-error">Failed to load profile: {error.message}</div>
    ) : (
      <div className="text-text-secondary">No profile data found.</div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-extrabold">Resume Viewer</h1>
        <p className="text-sm text-text-secondary">
          Edit any title or value and hover a field to move or delete it. Changes are saved automatically.
        </p>
        <p role="status" className="min-h-5 text-sm font-semibold text-text-secondary">
          {status === 'saving' ? 'Saving…' : null}
          {status === 'saved' ? 'All changes saved.' : null}
          {status === 'error' ? (
            <span className="text-error">
              Could not save your changes.{' '}
              <button type="button" onClick={retry} className="underline">
                Retry
              </button>
            </span>
          ) : null}
        </p>
      </div>

      {sections.map((section, index) => (
        <ProfileSection
          key={section.id}
          section={section}
          isFirst={index === 0}
          isLast={index === sections.length - 1}
          onChange={(update) =>
            save((current) => current.map((item) => (item.id === section.id ? update(item) : item)))
          }
          onMove={(offset) => save((current) => moveItem(current, index, offset))}
        />
      ))}
    </div>
  )
}
