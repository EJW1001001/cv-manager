import { useState } from 'react'
import { ArrowLeft, ArrowRight, Copy, Trash2 } from 'lucide-react'

import type { ProfileFieldData } from '../../types/profile'

const LONG_VALUE_THRESHOLD = 50

const inputClass =
  'min-w-0 flex-1 rounded-lg border border-transparent bg-bg-main px-3 py-2 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card'

const iconClass =
  'flex shrink-0 items-center justify-center rounded p-1 text-text-secondary hover:bg-hover hover:text-btn-primary disabled:pointer-events-none disabled:opacity-30'

function formatValue(value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join('\n')
  if (value !== null && typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value ?? '')
}

function parseEdit(original: unknown, text: string): unknown {
  // Blank lines are kept while typing, otherwise a new list item could never be started.
  if (Array.isArray(original)) return text === '' ? [] : text.split('\n')
  if (typeof original === 'number' && /^-?\d+$/.test(text)) return Number(text)
  return text
}

interface ProfileFieldProps {
  field: ProfileFieldData
  isFirst: boolean
  isLast: boolean
  onChange: (changes: Partial<ProfileFieldData>) => void
  onMove: (offset: number) => void
  onDelete: () => void
}

export default function ProfileField({ field, isFirst, isLast, onChange, onMove, onDelete }: ProfileFieldProps) {
  const { label, value } = field
  const text = formatValue(value)
  const isDict = value !== null && typeof value === 'object' && !Array.isArray(value)
  // Decided once, so the input is not swapped for a textarea (losing focus) while typing.
  // Long text takes the whole row; lists and short values take one column.
  const [isLongText] = useState(() => isDict || (!Array.isArray(value) && !text.startsWith('http') && text.length > LONG_VALUE_THRESHOLD))
  const isMultiline = isLongText || Array.isArray(value)
  const name = label || 'untitled field'

  function copy() {
    navigator.clipboard.writeText(text).catch(() => {})
  }

  function remove() {
    if (window.confirm(`Delete "${name}"?`)) onDelete()
  }

  return (
    <div className={`group flex min-w-0 flex-col gap-1 ${isLongText ? 'col-span-full' : ''}`}>
      <div className="flex items-center gap-1">
        <input
          className="min-w-0 flex-1 rounded border border-transparent bg-transparent px-1 text-xs font-bold uppercase tracking-wide text-text-secondary outline-none hover:border-border focus:border-btn-primary focus:bg-card"
          value={label}
          placeholder="Title"
          aria-label={`Title of ${name}`}
          onChange={(e) => onChange({ label: e.target.value })}
        />
        {/* Shown on hover or keyboard focus, to keep the grid clean. */}
        <div className="flex opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
          <button type="button" className={iconClass} disabled={isFirst} onClick={() => onMove(-1)} title="Move earlier" aria-label={`Move ${name} earlier`}>
            <ArrowLeft size={13} />
          </button>
          <button type="button" className={iconClass} disabled={isLast} onClick={() => onMove(1)} title="Move later" aria-label={`Move ${name} later`}>
            <ArrowRight size={13} />
          </button>
          <button type="button" className={iconClass} onClick={remove} title="Delete" aria-label={`Delete ${name}`}>
            <Trash2 size={13} />
          </button>
        </div>
      </div>
      <div className="flex items-start gap-2">
        {typeof value === 'boolean' ? (
          <select className={inputClass} value={String(value)} aria-label={name} onChange={(e) => onChange({ value: e.target.value === 'true' })}>
            <option value="true">Yes</option>
            <option value="false">No</option>
          </select>
        ) : isMultiline ? (
          <textarea
            className={`${inputClass} max-h-36 min-h-[60px]`}
            readOnly={isDict}
            rows={Math.min(text.split('\n').length, 6)}
            value={text}
            aria-label={name}
            onChange={(e) => !isDict && onChange({ value: parseEdit(value, e.target.value) })}
          />
        ) : (
          <input
            className={inputClass}
            value={text}
            aria-label={name}
            onChange={(e) => onChange({ value: parseEdit(value, e.target.value) })}
          />
        )}
        <button
          type="button"
          onClick={copy}
          title="Copy"
          className="flex shrink-0 items-center justify-center rounded-lg bg-bg-main p-2.5 text-text-secondary hover:bg-hover hover:text-btn-primary"
        >
          <Copy size={14} />
        </button>
      </div>
    </div>
  )
}
