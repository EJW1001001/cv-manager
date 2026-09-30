import { useEffect, useRef, useState } from 'react'
import { MessageSquareText, SendHorizontal, Sparkles } from 'lucide-react'

import type { DraftMessage } from '../../types/ats'

interface ChatPanelProps {
  messages: DraftMessage[]
  disabled: boolean
  sending: boolean
  onSend: (instruction: string) => void
}

export default function ChatPanel({ messages, disabled, sending, onSend }: ChatPanelProps) {
  const [text, setText] = useState('')
  const logRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [messages])

  function handleSend() {
    const instruction = text.trim()
    if (!instruction || disabled) return
    onSend(instruction)
    setText('')
  }

  return (
    <div className="flex min-h-[240px] flex-1 flex-col rounded-2xl border border-border bg-card p-4 shadow-sm">
      <div className="mb-2 flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
        <MessageSquareText size={14} strokeWidth={2.5} />
        Chat — ask for changes
      </div>

      <div ref={logRef} className="flex-1 overflow-y-auto rounded-xl bg-bg-main p-3 text-sm">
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
                className={`max-w-[85%] rounded-xl px-3 py-2 ${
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

      <div className="mt-3 flex gap-2">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSend()}
          disabled={disabled}
          placeholder='e.g. "Make the experience more technical"'
          className="flex-1 rounded-full border border-transparent bg-bg-main px-4 py-2.5 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card disabled:opacity-60"
        />
        <button
          type="button"
          onClick={handleSend}
          disabled={disabled || !text.trim()}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-btn-primary text-white shadow-sm hover:bg-btn-hover disabled:opacity-50"
        >
          <SendHorizontal size={16} />
        </button>
      </div>
    </div>
  )
}
