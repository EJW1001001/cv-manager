import { useState } from 'react'
import { ArrowDown, ArrowUp, Check, Plus, X } from 'lucide-react'

import ProfileField from './ProfileField'
import { moveItem } from '../../types/profile'
import type { ProfileFieldData, ProfileSectionData } from '../../types/profile'

interface ProfileSectionProps {
  section: ProfileSectionData
  isFirst: boolean
  isLast: boolean
  onChange: (update: (section: ProfileSectionData) => ProfileSectionData) => void
  onMove: (offset: number) => void
}

const addInputClass =
  'flex-1 rounded-lg border border-transparent bg-bg-main px-3 py-2 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card'

const iconClass =
  'flex items-center justify-center rounded-full p-1 text-text-secondary hover:bg-hover hover:text-btn-primary disabled:pointer-events-none disabled:opacity-30'

function newFieldId() {
  return `custom_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
}

export default function ProfileSection({ section, isFirst, isLast, onChange, onMove }: ProfileSectionProps) {
  const [adding, setAdding] = useState(false)
  const [newLabel, setNewLabel] = useState('')
  const [newValue, setNewValue] = useState('')
  const { title, fields } = section
  const trimmedLabel = newLabel.trim()

  function updateFields(update: (fields: ProfileFieldData[]) => ProfileFieldData[]) {
    onChange((current) => ({ ...current, fields: update(current.fields) }))
  }

  function reset() {
    setAdding(false)
    setNewLabel('')
    setNewValue('')
  }

  function submit() {
    if (!trimmedLabel) return
    updateFields((current) => [...current, { id: newFieldId(), label: trimmedLabel, value: newValue }])
    reset()
  }

  return (
    <div className="rounded-2xl border border-border bg-card p-5 shadow-sm">
      <div className="mb-4 flex items-center gap-1 border-b border-border pb-2">
        <input
          className="min-w-0 flex-1 rounded border border-transparent bg-transparent px-1 text-base font-extrabold outline-none hover:border-border focus:border-btn-primary"
          value={title}
          placeholder="Section title"
          aria-label={`Title of section ${title}`}
          onChange={(e) => onChange((current) => ({ ...current, title: e.target.value }))}
        />
        <button type="button" className={iconClass} disabled={isFirst} onClick={() => onMove(-1)} title="Move section up" aria-label={`Move section ${title} up`}>
          <ArrowUp size={16} />
        </button>
        <button type="button" className={iconClass} disabled={isLast} onClick={() => onMove(1)} title="Move section down" aria-label={`Move section ${title} down`}>
          <ArrowDown size={16} />
        </button>
        <button
          type="button"
          onClick={() => setAdding((open) => !open)}
          title={`Add a field to ${title}`}
          aria-label={`Add a field to ${title}`}
          className={iconClass}
        >
          <Plus size={18} />
        </button>
      </div>

      {adding ? (
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <input
            className={`${addInputClass} min-w-[160px]`}
            placeholder="Title (e.g. Annual salary)"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && submit()}
            autoFocus
          />
          <input
            className={`${addInputClass} min-w-[160px]`}
            placeholder="Value"
            value={newValue}
            onChange={(e) => setNewValue(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && submit()}
          />
          <button
            type="button"
            onClick={submit}
            disabled={!trimmedLabel}
            title="Add field"
            className="rounded-lg bg-btn-primary p-2.5 text-white hover:bg-btn-hover disabled:opacity-50"
          >
            <Check size={14} />
          </button>
          <button
            type="button"
            onClick={reset}
            title="Cancel"
            className="rounded-lg bg-bg-main p-2.5 text-text-secondary hover:bg-hover"
          >
            <X size={14} />
          </button>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-x-7 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
        {fields.map((field, index) => (
          <ProfileField
            key={field.id}
            field={field}
            isFirst={index === 0}
            isLast={index === fields.length - 1}
            onChange={(changes) =>
              updateFields((current) => current.map((item) => (item.id === field.id ? { ...item, ...changes } : item)))
            }
            onMove={(offset) => updateFields((current) => moveItem(current, index, offset))}
            onDelete={() => updateFields((current) => current.filter((item) => item.id !== field.id))}
          />
        ))}
      </div>
    </div>
  )
}
