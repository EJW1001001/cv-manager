import { Copy } from 'lucide-react'

const LONG_VALUE_THRESHOLD = 60

function formatValue(value: unknown): string {
  if (Array.isArray(value)) return value.map(String).join('\n')
  if (value !== null && typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value ?? '')
}

function parseEdit(original: unknown, text: string): unknown {
  if (typeof original === 'boolean') {
    return ['true', '1', 'yes', 'si', 'sí'].includes(text.trim().toLowerCase())
  }
  if (Array.isArray(original)) {
    return text
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
  }
  if (typeof original === 'number' && Number.isInteger(original)) {
    const parsed = Number(text)
    return Number.isFinite(parsed) ? parsed : text
  }
  return text
}

interface ProfileFieldProps {
  label: string
  value: unknown
  onChange: (value: unknown) => void
}

export default function ProfileField({ label, value, onChange }: ProfileFieldProps) {
  const text = formatValue(value)
  const isDict = value !== null && typeof value === 'object' && !Array.isArray(value)
  const isMultiline = Array.isArray(value) || isDict || text.length > LONG_VALUE_THRESHOLD

  function copy() {
    navigator.clipboard.writeText(text).catch(() => {})
  }

  return (
    <div className={`flex flex-col gap-1 ${isMultiline ? 'col-span-2' : ''}`}>
      <span className="text-xs font-bold uppercase tracking-wide text-text-secondary">
        {label.replace(/_/g, ' ')}
      </span>
      <div className="flex items-start gap-2">
        {isMultiline ? (
          <textarea
            className="max-h-36 min-h-[60px] flex-1 rounded-lg border border-transparent bg-bg-main px-3 py-2 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card"
            readOnly={isDict}
            value={text}
            onChange={(e) => !isDict && onChange(parseEdit(value, e.target.value))}
          />
        ) : (
          <input
            className="flex-1 rounded-lg border border-transparent bg-bg-main px-3 py-2 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card"
            value={text}
            onChange={(e) => onChange(parseEdit(value, e.target.value))}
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
