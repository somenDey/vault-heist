// Light or dark. It follows the device until the player uses the lamp button, then keeps
// their choice. index.html sets the theme on first load; the colours are in styles/index.css.

import { useSyncExternalStore } from 'react'
import { reducedMotion } from './motion'

export type Theme = 'light' | 'dark'

const THEME_KEY = 'vault-heist.theme'
const listeners = new Set<() => void>()

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

function apply(theme: Theme): void {
  document.documentElement.dataset.theme = theme
  for (const listener of listeners) listener()
}

/** Call once, when the app starts: keep up if the device changes theme. */
export function followDeviceTheme(): void {
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (event) => {
    if (!localStorage.getItem(THEME_KEY)) apply(event.matches ? 'dark' : 'light')
  })
}

export function useTheme(): Theme {
  return useSyncExternalStore((onChange) => {
    listeners.add(onChange)
    return () => listeners.delete(onChange)
  }, currentTheme)
}

/** Switch theme and remember it. The new colours spread out in a circle from `from`. */
export function switchTheme(from: Element): void {
  const next: Theme = currentTheme() === 'dark' ? 'light' : 'dark'
  localStorage.setItem(THEME_KEY, next)
  if (!document.startViewTransition || reducedMotion()) {
    apply(next)
    return
  }
  const root = document.documentElement
  const { x, y, width, height } = from.getBoundingClientRect()
  root.style.setProperty('--wipe-x', `${x + width / 2}px`)
  root.style.setProperty('--wipe-y', `${y + height / 2}px`)
  root.classList.add('wipe')
  const wipe = document.startViewTransition(() => apply(next))
  void wipe.finished.finally(() => root.classList.remove('wipe'))
  // A second press skips the first wipe. That is fine, and not an error worth reporting.
  wipe.ready.catch(() => {})
}
