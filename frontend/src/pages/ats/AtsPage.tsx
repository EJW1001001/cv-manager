import { useState } from 'react'
import { BookText, FileCode2, MessageSquareCode, Sparkles } from 'lucide-react'

import DocumentEditorPane from './DocumentsTab'
import GeneratorTab from './GeneratorTab'
import PromptsTab from './PromptsTab'
import { useDocumentsEditor } from './useDocumentsEditor'

const TABS = [
  { key: 'generator', label: 'Generator', icon: Sparkles },
  { key: 'base', label: 'Base Document', icon: FileCode2 },
  { key: 'characteristics', label: 'Characteristics Document', icon: BookText },
  { key: 'prompts', label: 'System Prompts', icon: MessageSquareCode },
] as const

type TabKey = (typeof TABS)[number]['key']

export default function AtsPage() {
  const [activeTab, setActiveTab] = useState<TabKey>('generator')
  const documents = useDocumentsEditor()

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-extrabold">Resume Generator</h1>
        <p className="text-sm text-text-secondary">
          Tailor a resume to a job description using your Knowledge Base, then refine it via chat.
        </p>
      </div>

      <div className="flex gap-1 rounded-full border border-border bg-card p-1 shadow-sm w-fit">
        {TABS.map((tab) => {
          const Icon = tab.icon
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold transition-colors ${
                activeTab === tab.key
                  ? 'bg-btn-primary text-white shadow-sm'
                  : 'text-text-secondary hover:bg-hover hover:text-btn-primary'
              }`}
            >
              <Icon size={15} strokeWidth={2.25} />
              {tab.label}
            </button>
          )
        })}
      </div>

      <div hidden={activeTab !== 'generator'}>
        <GeneratorTab />
      </div>
      <div hidden={activeTab !== 'base'}>
        <DocumentEditorPane
          value={documents.baseDoc}
          onChange={documents.setBaseDoc}
          placeholder="LaTeX: your personal information, summary, education, languages..."
          isLoading={documents.isLoading}
          isSaving={documents.isSaving}
          kind="latex"
        />
      </div>
      <div hidden={activeTab !== 'characteristics'}>
        <DocumentEditorPane
          value={documents.charsDoc}
          onChange={documents.setCharsDoc}
          placeholder="Markdown: skills, certifications, experience, projects..."
          isLoading={documents.isLoading}
          isSaving={documents.isSaving}
          kind="markdown"
        />
      </div>
      <div hidden={activeTab !== 'prompts'}>
        <PromptsTab />
      </div>
    </div>
  )
}
