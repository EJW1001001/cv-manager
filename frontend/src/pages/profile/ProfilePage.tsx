import { useEffect, useState } from 'react'

import { useProfile } from '../../api/profile'
import type { ProfileData } from '../../api/profile'
import ProfileSection from './ProfileSection'

interface LanguageEntry {
  language: string
  level?: string
}

export default function ProfilePage() {
  const { data, isLoading, isError, error } = useProfile()
  const [profile, setProfile] = useState<ProfileData | null>(null)
  const [languages, setLanguages] = useState<Record<string, string>>({})

  useEffect(() => {
    if (!data) return
    setProfile(JSON.parse(JSON.stringify(data)))
    const languagesDict: Record<string, string> = {}
    const rawLanguages = (data.languages as LanguageEntry[] | undefined) ?? []
    for (const entry of rawLanguages) {
      if (entry && typeof entry === 'object' && entry.language) {
        languagesDict[entry.language] = entry.level ?? ''
      }
    }
    setLanguages(languagesDict)
  }, [data])

  function updateField(sectionKey: string, key: string, value: unknown) {
    setProfile((prev) => {
      if (!prev) return prev
      const section = (prev[sectionKey] as Record<string, unknown>) ?? {}
      return { ...prev, [sectionKey]: { ...section, [key]: value } }
    })
  }

  if (isLoading) {
    return <div className="text-text-secondary">Loading profile…</div>
  }

  if (isError) {
    return <div className="text-error">Failed to load profile: {(error as Error).message}</div>
  }

  if (!profile) {
    return <div className="text-text-secondary">No profile data found.</div>
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-extrabold">Resume Viewer</h1>
        <p className="text-sm text-text-secondary">Your profile at a glance — edits stay in memory for this session.</p>
      </div>

      <ProfileSection
        title="Personal Information"
        values={profile.personal_information as Record<string, unknown>}
        onChange={(key, value) => updateField('personal_information', key, value)}
      />
      <ProfileSection
        title="Education"
        values={profile.education as Record<string, unknown>}
        onChange={(key, value) => updateField('education', key, value)}
      />
      <ProfileSection
        title="Languages"
        values={languages}
        onChange={(key, value) => setLanguages((prev) => ({ ...prev, [key]: String(value) }))}
      />
      <ProfileSection
        title="Employment"
        values={profile.employment as Record<string, unknown>}
        onChange={(key, value) => updateField('employment', key, value)}
      />
      <ProfileSection
        title="Salary"
        values={profile.salary as Record<string, unknown>}
        onChange={(key, value) => updateField('salary', key, value)}
      />
      {profile.profiles ? (
        <ProfileSection
          title="Profiles"
          values={profile.profiles as Record<string, unknown>}
          onChange={(key, value) => updateField('profiles', key, value)}
        />
      ) : null}
      <ProfileSection
        title="Preferences"
        values={profile.preferences as Record<string, unknown>}
        onChange={(key, value) => updateField('preferences', key, value)}
      />
    </div>
  )
}
