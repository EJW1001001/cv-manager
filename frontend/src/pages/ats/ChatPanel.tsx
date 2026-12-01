import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'
import { MessageSquareText, Mic, MicOff, SendHorizontal, Sparkles, Square } from 'lucide-react'

import type { DraftMessage } from '../../types/ats'
import { usePersistentState } from '../../utils/usePersistentState'
import { useSpeechLang, useSpeechToText } from './useSpeechToText'

interface ChatPanelProps {
  messages: DraftMessage[]
  disabled: boolean
  sending: boolean
  onSend: (instruction: string) => void
  onStop?: () => void
}

export default function ChatPanel({ messages, disabled, sending, onSend, onStop }: ChatPanelProps) {
  const [text, setText] = usePersistentState('ats.chatInput', '')
  const logRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const { lang, setLang } = useSpeechLang()

  const appendTranscript = useCallback((transcript: string) => {
    setText((prev) => (prev.trim() ? `${prev.trimEnd()} ${transcript}` : transcript))
  }, [setText])

  const speech = useSpeechToText({ lang, onFinal: appendTranscript })
  const { cancel: cancelSpeech } = speech

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [messages])

  // Grow the input with its content (up to its max height) and show the newest text.
  useLayoutEffect(() => {
    const input = inputRef.current
    if (!input) return
    input.style.height = 'auto'
    input.style.height = `${input.scrollHeight + input.offsetHeight - input.clientHeight}px`
    if (speech.listening) input.scrollTop = input.scrollHeight
  }, [text, speech.listening])

  useEffect(() => {
    if (disabled) cancelSpeech()
  }, [disabled, cancelSpeech])

  function handleSend() {
    const instruction = text.trim()
    if (!instruction || disabled) return
    cancelSpeech()
    onSend(instruction)
    setText('')
  }

  const micTitle = !speech.supported
    ? 'Voice dictation is not supported in this browser — use Chrome or Edge'
    : speech.listening
      ? 'Stop dictation'
      : `Dictate an instruction (${lang === 'es-CR' ? 'Spanish' : 'English'})`

  return (
    <div className="flex min-h-[240px] flex-1 flex-col rounded-2xl border border-border bg-card p-4 shadow-sm">
      <div className="mb-2 flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
        <MessageSquareText size={14} strokeWidth={2.5} />
        Chat — ask for changes
      </div>

      <div ref={logRef} className="min-h-0 flex-1 overflow-y-autorounded-xl bg-bg-main p-3 text-sm">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-text-secondary">
            <Sparkles size={20} className="text-btn-primary/50" />
            Generate a resume, then ask for refinements here.
          </div>
        ) : (
          <div className="flex flex-col gap-2.5">
            {messages.map((message) => (
              <div
                key={message.id}
                className={`max-w-[85%] whitespace-pre-wrap break-words rounded-xl px-3 py-2 ${
                  message.role === 'user' ? 'ml-auto bg-btn-primary text-white' : 'bg-card text-text-primary shadow-sm'
                }`}
              >
                {message.content}
              </div>
            ))}
            {sending ? (
              <div className="max-w-[85%] rounded-xl bg-card px-3 py-2 italic text-text-secondary shadow-sm">
                AI is thinking…
              </div>
            ) : null}
          </div>
        )}
      </div>

      {speech.listening || speech.error ? (
        <div className="mt-2 flex items-start gap-2 px-1 text-xs">
          {speech.listening ? (
            <>
              <span className="mt-1 h-2 w-2 shrink-0 animate-pulse rounded-full bg-error" />
              {/* Reversed column keeps the latest words visible once the text scrolls. */}
              <div className="flex max-h-16 min-w-0 flex-1 flex-col-reverse overflow-y-auto">
                <span className="break-words italic text-text-secondary">{speech.interim || 'Listening…'}</span>
              </div>
            </>
          ) : (
            <span className="text-error">{speech.error}</span>
          )}
        </div>
      ) : null}

      <div className="mt-3 flex items-end gap-2">
        <textarea
          ref={inputRef}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // Shift+Enter inserts a line break; Enter alone sends.
            if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return
            e.preventDefault()
            handleSend()
          }}
          disabled={disabled}
          placeholder='e.g. "Make the experience more technical"'
          className="max-h-32 min-h-10 min-w-0 flex-1 resize-none rounded-2xl border border-transparent bg-bg-main px-4 py-2 text-sm leading-5 outline-none transition-colors focus:border-btn-primary focus:bg-card disabled:opacity-60"
        />
        <button
          type="button"
          onClick={() => setLang(lang === 'es-CR' ? 'en-US' : 'es-CR')}
          disabled={!speech.supported || speech.listening}
          title={`Dictation language: ${lang === 'es-CR' ? 'Spanish (Costa Rica)' : 'English (US)'} — click to switch`}
          aria-label="Toggle dictation language"
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-border bg-card text-xs font-bold text-text-secondary shadow-sm hover:text-btn-primary disabled:opacity-50"
        >
          {lang === 'es-CR' ? 'ES' : 'EN'}
        </button>
        <button
          type="button"
          onClick={() => speech.supported && speech.toggle()}
          disabled={speech.supported && disabled && !speech.listening}
          aria-disabled={!speech.supported}
          title={micTitle}
          aria-label={micTitle}
          aria-pressed={speech.listening}
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full shadow-sm disabled:opacity-50 ${
            !speech.supported
              ? 'cursor-not-allowed border border-border bg-card text-text-secondary opacity-50'
              : speech.listening
                ? 'animate-pulse bg-error text-white'
                : 'border border-border bg-card text-text-secondary hover:text-btn-primary'
          }`}
        >
          {!speech.supported ? <MicOff size={16} /> : speech.listening ? <Square size={14} fill="currentColor" /> : <Mic size={16} />}
        </button>
        {sending && onStop ? (
          <button
            type="button"
            onClick={onStop}
            title="Stop the agent"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-error text-white shadow-sm hover:opacity-90"
          >
            <Square size={14} fill="currentColor" />
          </button>
        ) : (
          <button
            type="button"
            onClick={handleSend}
            disabled={disabled || !text.trim()}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-btn-primary text-white shadow-sm hover:bg-btn-hover disabled:opacity-50"
          >
            <SendHorizontal size={16} />
          </button>
        )}
      </div>
    </div>
  )
}
