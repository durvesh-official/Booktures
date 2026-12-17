import { useSyncExternalStore } from 'react'

export type Appearance = 'dark' | 'light'
const STORAGE_KEY = 'booktures.reader-theme'
const CHANGE_EVENT = 'booktures:appearance'
let sessionAppearance: Appearance = 'dark'
let sessionOnly = false

function getAppearance(): Appearance {
  if (sessionOnly) return sessionAppearance
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'light' ? 'light' : 'dark'
  } catch {
    return sessionAppearance
  }
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGE_EVENT, onChange)
  window.addEventListener('storage', onChange)
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange)
    window.removeEventListener('storage', onChange)
  }
}

function toggleAppearance() {
  sessionAppearance = getAppearance() === 'dark' ? 'light' : 'dark'
  try {
    window.localStorage.setItem(STORAGE_KEY, sessionAppearance)
  } catch {
    // Keep the preference for the current session when storage is unavailable.
    sessionOnly = true
  }
  window.dispatchEvent(new Event(CHANGE_EVENT))
}

export function useAppearance() {
  return { theme: useSyncExternalStore(subscribe, getAppearance), toggleAppearance }
}
