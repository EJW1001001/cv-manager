import { useRef, useState } from 'react'
import { CheckCircle2, UploadCloud, X } from 'lucide-react'

interface DropZoneProps {
  title: string
  hint: string
  accept: string
  filename: string | null
  onFile: (file: File) => void
  onClear?: () => void
}

export default function DropZone({ title, hint, accept, filename, onFile, onClear }: DropZoneProps) {
  const [isDragging, setIsDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setIsDragging(false)
    const file = event.dataTransfer.files?.[0]
    if (file) onFile(file)
  }

  function handleInputChange(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (file) onFile(file)
    event.target.value = ''
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setIsDragging(true)
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
      onClick={() => inputRef.current?.click()}
      className={`group relative flex min-h-[132px] cursor-pointer flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed p-5 text-center transition-colors ${
        isDragging
          ? 'border-btn-primary bg-hover'
          : filename
            ? 'border-success/40 bg-success/5'
            : 'border-border bg-card hover:border-btn-primary/50 hover:bg-hover/40'
      }`}
    >
      {filename && onClear ? (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            onClear()
          }}
          className="absolute right-2 top-2 rounded-full p-1 text-text-secondary hover:bg-card hover:text-error"
        >
          <X size={14} />
        </button>
      ) : null}

      <div
        className={`flex h-9 w-9 items-center justify-center rounded-full ${
          filename ? 'bg-success/15 text-success' : 'bg-hover text-btn-primary'
        }`}
      >
        {filename ? <CheckCircle2 size={18} /> : <UploadCloud size={18} />}
      </div>
      <div className="text-sm font-bold text-text-primary">{title}</div>
      {filename ? (
        <div className="max-w-full truncate text-xs font-semibold text-success">{filename}</div>
      ) : (
        <div className="text-xs text-text-secondary">{hint}</div>
      )}
      <input ref={inputRef} type="file" accept={accept} className="hidden" onChange={handleInputChange} />
    </div>
  )
}
