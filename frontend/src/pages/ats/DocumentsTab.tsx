import { useEffect, useState } from 'react'
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import { AlertTriangle, Check, Loader2, Pencil, RefreshCw, Eye } from 'lucide-react'

import { useCompileBaseDocumentPreview, baseDocumentPreviewUrl } from '../../api/ats'

type DocumentKind = 'latex' | 'markdown'
type Mode = 'edit' | 'preview'

interface DocumentEditorPaneProps {
  value: string
  onChange: (value: string) => void
  placeholder: string
  isLoading: boolean
  isSaving: boolean
  kind: DocumentKind
}

const proseClass =
  '[&_h1]:mt-4 [&_h1]:mb-2 [&_h1]:text-xl [&_h1]:font-extrabold [&_h1]:first:mt-0 ' +
  '[&_h2]:mt-4 [&_h2]:mb-2 [&_h2]:text-lg [&_h2]:font-bold [&_h2]:first:mt-0 ' +
  '[&_h3]:mt-3 [&_h3]:mb-1.5 [&_h3]:text-base [&_h3]:font-bold ' +
  '[&_p]:mb-3 [&_p]:leading-relaxed ' +
  '[&_ul]:mb-3 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:mb-3 [&_ol]:list-decimal [&_ol]:pl-5 [&_li]:mb-1 ' +
  '[&_strong]:font-bold [&_em]:italic ' +
  '[&_a]:text-btn-primary [&_a]:underline ' +
  '[&_code]:rounded [&_code]:bg-bg-main [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-[13px] ' +
  '[&_hr]:my-4 [&_hr]:border-border'

function MarkdownPreview({ value }: { value: string }) {
  const html = DOMPurify.sanitize(marked.parse(value, { async: false }) as string)
  return (
    <div className={`min-h-[65vh] overflow-y-auto p-5 text-sm text-text-primary ${proseClass}`}>
      {value.trim() ? (
        // eslint-disable-next-line react/no-danger
        <div dangerouslySetInnerHTML={{ __html: html }} />
      ) : (
        <div className="text-text-secondary">Nothing to preview yet.</div>
      )}
    </div>
  )
}

function LatexPreview({ value }: { value: string }) {
  const compileMutation = useCompileBaseDocumentPreview()
  const [version, setVersion] = useState(0)
  const [compiledOnce, setCompiledOnce] = useState(false)

  function compile() {
    compileMutation.mutate(value, {
      onSuccess: () => {
        setVersion((v) => v + 1)
        setCompiledOnce(true)
      },
    })
  }

  useEffect(() => {
    compile()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="flex min-h-[65vh] flex-col">
      <div className="flex items-center justify-between border-b border-border bg-bg-main px-4 py-2">
        <div className="text-xs text-text-secondary">
          {compileMutation.isPending
            ? 'Compiling LaTeX…'
            : compileMutation.isError
              ? 'Compilation failed'
              : 'Compiled from the current text'}
        </div>
        <button
          type="button"
          onClick={compile}
          disabled={compileMutation.isPending}
          className="flex items-center gap-1.5 rounded-full bg-card px-3 py-1.5 text-xs font-bold text-text-primary shadow-sm hover:bg-hover hover:text-btn-primary disabled:opacity-50"
        >
          {compileMutation.isPending ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
          Recompile
        </button>
      </div>

      {compileMutation.isError ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 p-6 text-center">
          <AlertTriangle size={24} className="text-error" />
          <div className="text-sm font-semibold text-error">Could not compile this LaTeX document</div>
          <div className="max-w-md text-xs text-text-secondary">{(compileMutation.error as Error).message}</div>
        </div>
      ) : compiledOnce ? (
        <iframe title="Base document preview" src={baseDocumentPreviewUrl(version)} className="min-h-[60vh] w-full flex-1" />
      ) : (
        <div className="flex flex-1 items-center justify-center text-sm text-text-secondary">
          <Loader2 size={18} className="mr-2 animate-spin" />
          Compiling…
        </div>
      )}
    </div>
  )
}

export default function DocumentEditorPane({ value, onChange, placeholder, isLoading, isSaving, kind }: DocumentEditorPaneProps) {
  const [mode, setMode] = useState<Mode>('edit')

  if (isLoading) {
    return <div className="text-text-secondary">Loading document…</div>
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <div className="flex items-center justify-end gap-1 border-b border-border p-2">
        <div className="flex gap-1 rounded-full bg-bg-main p-1">
          <button
            type="button"
            onClick={() => setMode('edit')}
            className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-bold transition-colors ${
              mode === 'edit' ? 'bg-card text-btn-primary shadow-sm' : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            <Pencil size={12} />
            Edit
          </button>
          <button
            type="button"
            onClick={() => setMode('preview')}
            className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-bold transition-colors ${
              mode === 'preview' ? 'bg-card text-btn-primary shadow-sm' : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            <Eye size={12} />
            Preview
          </button>
        </div>
      </div>

      {mode === 'edit' ? (
        <>
          <textarea
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={placeholder}
            spellCheck={false}
            className="min-h-[65vh] w-full resize-none bg-transparent p-5 font-mono text-sm leading-relaxed outline-none"
          />
          <div className="flex items-center justify-end gap-1.5 border-t border-border px-4 py-2 text-xs text-text-secondary">
            {isSaving ? (
              <>
                <Loader2 size={12} className="animate-spin" />
                Saving…
              </>
            ) : (
              <>
                <Check size={12} className="text-success" />
                Saved
              </>
            )}
          </div>
        </>
      ) : kind === 'markdown' ? (
        <MarkdownPreview value={value} />
      ) : (
        <LatexPreview value={value} />
      )}
    </div>
  )
}
