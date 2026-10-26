import { useEffect, useRef, useState } from 'react'

import { useDocuments, useSaveDocuments } from '../../api/ats'

const SAVE_DEBOUNCE_MS = 800

/**
 * State for the Documents tab: both knowledge-base documents with debounced autosave.
 *
 * Edits update local state immediately and are saved 800 ms after the last keystroke.
 * The latest values are also kept in refs (`baseDocRef` / `charsDocRef`) so the debounced
 * save, and callers such as the PDF preview, always read the newest text.
 *
 * @returns Current texts, setters, loading/saving flags and the refs.
 */
export function useDocumentsEditor() {
  const { data, isLoading } = useDocuments()
  const saveMutation = useSaveDocuments()

  const [baseDoc, setBaseDocState] = useState('')
  const [charsDoc, setCharsDocState] = useState('')
  const baseRef = useRef('')
  const charsRef = useRef('')
  const timerRef = useRef<number | undefined>(undefined)

  useEffect(() => {
    if (!data) return
    setBaseDocState(data.base_document)
    setCharsDocState(data.characteristics_document)
    baseRef.current = data.base_document
    charsRef.current = data.characteristics_document
  }, [data])

  function scheduleSave() {
    if (timerRef.current) window.clearTimeout(timerRef.current)
    timerRef.current = window.setTimeout(() => {
      saveMutation.mutate({ base_document: baseRef.current, characteristics_document: charsRef.current })
    }, SAVE_DEBOUNCE_MS)
  }

  function setBaseDoc(value: string) {
    baseRef.current = value
    setBaseDocState(value)
    scheduleSave()
  }

  function setCharsDoc(value: string) {
    charsRef.current = value
    setCharsDocState(value)
    scheduleSave()
  }

  return {
    baseDoc,
    charsDoc,
    setBaseDoc,
    setCharsDoc,
    isLoading,
    isSaving: saveMutation.isPending,
    baseDocRef: baseRef,
    charsDocRef: charsRef,
  }
}
