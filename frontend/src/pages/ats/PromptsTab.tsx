import { useEffect, useRef, useState } from 'react'
import { Check, Loader2, Lock, RotateCcw } from 'lucide-react'

import { usePrompts, useSavePrompts } from '../../api/ats'

const SAVE_DEBOUNCE_MS = 800

export default function PromptsTab() {
  const { data: prompts, isLoading } = usePrompts()
  const saveMutation = useSavePrompts()

  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const pendingRef = useRef<Record<string, string | null>>({})
  const timerRef = useRef<number | undefined>(undefined)

  // Seed local edits once; later refetches must not overwrite what the user is typing.
  useEffect(() => {
    if (!prompts || Object.keys(drafts).length > 0) return
    setDrafts(Object.fromEntries(prompts.map((p) => [p.key, p.content])))
    setSelectedKey((current) => current ?? prompts[0]?.key ?? null)
  }, [prompts, drafts])

  function flush() {
    const pending = pendingRef.current
    pendingRef.current = {}
    if (Object.keys(pending).length > 0) saveMutation.mutate(pending)
  }

  function scheduleSave(key: string, value: string | null) {
    pendingRef.current[key] = value
    if (timerRef.current) window.clearTimeout(timerRef.current)
    timerRef.current = window.setTimeout(flush, SAVE_DEBOUNCE_MS)
  }

  if (isLoading || !prompts) {
    return <div className="text-text-secondary">Loading prompts…</div>
  }

  const selected = prompts.find((p) => p.key === selectedKey) ?? prompts[0]
  const value = drafts[selected.key] ?? selected.content
  const isModified = value !== selected.default
  const missingPlaceholders = selected.placeholders.filter((name) => !value.includes(`{${name}}`))

  function handleChange(next: string) {
    setDrafts((current) => ({ ...current, [selected.key]: next }))
    scheduleSave(selected.key, next)
  }

  function handleReset() {
    setDrafts((current) => ({ ...current, [selected.key]: selected.default }))
    scheduleSave(selected.key, null)
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
      <div className="flex flex-col gap-1 rounded-2xl border border-border bg-card p-2 shadow-sm h-fit">
        {prompts.map((prompt) => {
          const custom = (drafts[prompt.key] ?? prompt.content) !== prompt.default
          return (
            <button
              key={prompt.key}
              type="button"
              onClick={() => setSelectedKey(prompt.key)}
              className={`flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-sm font-semibold transition-colors ${
                prompt.key === selected.key
                  ? 'bg-btn-primary text-white shadow-sm'
                  : 'text-text-secondary hover:bg-hover hover:text-btn-primary'
              }`}
            >
              <span>{prompt.label}</span>
              {custom && (
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                    prompt.key === selected.key ? 'bg-white/20 text-white' : 'bg-bg-main text-btn-primary'
                  }`}
                >
                  Custom
                </span>
              )}
            </button>
          )
        })}
      </div>

      <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border p-4">
          <div>
            <div className="text-base font-bold">{selected.label}</div>
            <div className="text-xs text-text-secondary">{selected.description}</div>
            {selected.placeholders.length > 0 && (
              <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-text-secondary">
                Placeholders:
                {selected.placeholders.map((name) => (
                  <code key={name} className="rounded bg-bg-main px-1.5 py-0.5 font-mono text-[12px] text-text-primary">
                    {`{${name}}`}
                  </code>
                ))}
                <span>— replaced with the admissibility rule for the chosen percentage.</span>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={handleReset}
            disabled={!isModified}
            className="flex items-center gap-1.5 rounded-full bg-bg-main px-3 py-1.5 text-xs font-bold text-text-primary shadow-sm hover:bg-hover hover:text-btn-primary disabled:opacity-40"
          >
            <RotateCcw size={12} />
            Reset to default
          </button>
        </div>

        <textarea
          value={value}
          onChange={(e) => handleChange(e.target.value)}
          spellCheck={false}
          className="min-h-[45vh] w-full resize-y bg-transparent p-5 font-mono text-sm leading-relaxed outline-none"
        />

        {missingPlaceholders.length > 0 && (
          <div className="border-t border-border px-5 py-2 text-xs text-error">
            {missingPlaceholders.map((name) => `{${name}}`).join(', ')} is not in the prompt, so the admissibility
            slider will have no effect here.
          </div>
        )}

        <div className="border-t border-border bg-bg-main px-5 py-3">
          <div className="mb-1 flex items-center gap-1.5 text-xs font-bold text-text-secondary">
            <Lock size={12} />
            Output format (fixed — always appended, the app depends on it)
          </div>
          <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap font-mono text-[12px] text-text-secondary">
            {selected.output_format}
          </pre>
        </div>

        <div className="flex items-center justify-end gap-1.5 border-t border-border px-4 py-2 text-xs text-text-secondary">
          {saveMutation.isPending ? (
            <>
              <Loader2 size={12} className="animate-spin" />
              Saving…
            </>
          ) : saveMutation.isError ? (
            <span className="text-error">Could not save: {(saveMutation.error as Error).message}</span>
          ) : (
            <>
              <Check size={12} className="text-success" />
              Saved
            </>
          )}
        </div>
      </div>
    </div>
  )
}
