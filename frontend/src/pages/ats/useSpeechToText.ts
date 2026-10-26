import { useCallback, useEffect, useRef, useState } from 'react'

/* Minimal Web Speech API typings (not shipped in lib.dom for every TS version). */
interface SpeechAlternative {
  readonly transcript: string
}

interface SpeechResult {
  readonly isFinal: boolean
  readonly length: number
  readonly [index: number]: SpeechAlternative
}

interface SpeechResultList {
  readonly length: number
  readonly [index: number]: SpeechResult
}

interface SpeechResultEvent extends Event {
  readonly resultIndex: number
  readonly results: SpeechResultList
}

interface SpeechErrorEvent extends Event {
  readonly error: string
}

interface SpeechRecognizer {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: ((event: SpeechErrorEvent) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechRecognizerCtor = new () => SpeechRecognizer

interface WindowWithSpeech {
  SpeechRecognition?: SpeechRecognizerCtor
  webkitSpeechRecognition?: SpeechRecognizerCtor
}

const RecognizerCtor: SpeechRecognizerCtor | undefined =
  typeof window === 'undefined'
    ? undefined
    : ((window as unknown as WindowWithSpeech).SpeechRecognition ??
      (window as unknown as WindowWithSpeech).webkitSpeechRecognition)

export type SpeechLang = 'es-CR' | 'en-US'

const LANG_STORAGE_KEY = 'cv-manager.speechLang'

function readStoredLang(): SpeechLang {
  try {
    const stored = window.localStorage.getItem(LANG_STORAGE_KEY)
    return stored === 'en-US' ? 'en-US' : 'es-CR'
  } catch {
    return 'es-CR'
  }
}

/** Dictation language (`es-CR` or `en-US`), remembered in `localStorage`. */
export function useSpeechLang() {
  const [lang, setLangState] = useState<SpeechLang>(readStoredLang)

  const setLang = useCallback((next: SpeechLang) => {
    setLangState(next)
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, next)
    } catch {
      // storage unavailable (private mode, blocked site data) — keep in memory only
    }
  }, [])

  return { lang, setLang }
}

/** User-facing message for a Web Speech API error code; `null` for user aborts. */
function errorMessage(code: string): string | null {
  switch (code) {
    case 'aborted':
      return null
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Microphone access was denied. Allow it in the browser’s site settings.'
    case 'no-speech':
      return 'No speech detected. Try again.'
    case 'audio-capture':
      return 'No microphone found.'
    case 'network':
      return 'Speech recognition needs an internet connection.'
    case 'language-not-supported':
      return 'This language is not supported by your browser.'
    default:
      return 'Speech recognition failed. Try again.'
  }
}

interface UseSpeechToTextOptions {
  lang: SpeechLang
  /** Called with each finalized chunk of transcript. */
  onFinal: (transcript: string) => void
}

/**
 * Browser speech-to-text (Web Speech API) for the resume chat box.
 *
 * Final transcript chunks are delivered through `onFinal`; the in-progress phrase is
 * exposed as `interim` for live display. `supported` is `false` in browsers without the
 * API (e.g. Firefox), in which case the UI should hide the microphone button.
 *
 * @returns `supported`, `listening`, `interim`, `error` and `start` / `stop` /
 *   `cancel` / `toggle` controls. The recognizer is aborted on unmount.
 */
export function useSpeechToText({ lang, onFinal }: UseSpeechToTextOptions) {
  const supported = RecognizerCtor !== undefined
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState<string | null>(null)
  const recognizerRef = useRef<SpeechRecognizer | null>(null)
  const onFinalRef = useRef(onFinal)

  useEffect(() => {
    onFinalRef.current = onFinal
  }, [onFinal])

  /** Stop listening; audio already captured is still transcribed. */
  const stop = useCallback(() => {
    recognizerRef.current?.stop()
  }, [])

  /** Stop listening and discard any pending (not yet final) transcript. */
  const cancel = useCallback(() => {
    const recognizer = recognizerRef.current
    if (!recognizer) return
    recognizer.onresult = null
    recognizer.abort()
  }, [])

  const start = useCallback(() => {
    if (!RecognizerCtor || recognizerRef.current) return
    const recognizer = new RecognizerCtor()
    recognizer.lang = lang
    recognizer.continuous = true
    recognizer.interimResults = true

    recognizer.onresult = (event) => {
      let finalText = ''
      let interimText = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i]
        if (result.isFinal) finalText += result[0].transcript
        else interimText += result[0].transcript
      }
      setInterim(interimText.trim())
      if (finalText.trim()) onFinalRef.current(finalText.trim())
    }
    recognizer.onerror = (event) => {
      setError(errorMessage(event.error))
    }
    recognizer.onend = () => {
      recognizerRef.current = null
      setListening(false)
      setInterim('')
    }

    recognizerRef.current = recognizer
    setError(null)
    setInterim('')
    try {
      recognizer.start()
      setListening(true)
    } catch {
      recognizerRef.current = null
      setError('Could not start the microphone. Try again.')
    }
  }, [lang])

  const toggle = useCallback(() => {
    if (recognizerRef.current) stop()
    else start()
  }, [start, stop])

  useEffect(() => {
    return () => {
      const recognizer = recognizerRef.current
      if (!recognizer) return
      recognizer.onresult = null
      recognizer.onerror = null
      recognizer.onend = null
      recognizer.abort()
      recognizerRef.current = null
    }
  }, [])

  return { supported, listening, interim, error, start, stop, cancel, toggle }
}
