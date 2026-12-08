/**
 * Light / dark theme.
 *
 * The theme lives on <html data-theme="light|dark"> so plain CSS variables
 * (src/index.css) switch everything. index.html sets it before React loads;
 * this module reads and changes it.
 */

import { useEffect, useState } from 'react'

const KEY = 'medscan-theme'

export function getTheme() {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

export function setTheme(theme) {
  document.documentElement.dataset.theme = theme
  try { localStorage.setItem(KEY, theme) } catch { /* private mode */ }
  window.dispatchEvent(new CustomEvent('medscan-theme', { detail: theme }))
}

/** Current theme, re-rendering when it changes. */
export function useTheme() {
  const [theme, set] = useState(getTheme)
  useEffect(() => {
    const on = e => set(e.detail)
    window.addEventListener('medscan-theme', on)
    return () => window.removeEventListener('medscan-theme', on)
  }, [])
  return theme
}

/** True when the user asked the OS for less motion. */
export function useReducedMotion() {
  const query = '(prefers-reduced-motion: reduce)'
  const [reduced, set] = useState(() => window.matchMedia?.(query).matches ?? false)
  useEffect(() => {
    const mq = window.matchMedia?.(query)
    if (!mq) return
    const on = () => set(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return reduced
}
