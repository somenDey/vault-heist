// Small animation helpers, shared by Gus and the level screen.

import { play } from './sound'

/** True if the player asked their device for less movement (or the browser can't say). */
export function reducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? true
}

/** Play a one-off CSS animation: add a class, then take it away again.
 *
 * React doesn't manage these classes. Changing the class name through React wouldn't restart
 * an animation that is already playing. */
export function pulse(element: Element | null | undefined, name: string, ms: number): void {
  if (!element) return
  element.classList.remove(name)
  element.getBoundingClientRect() // Makes the browser notice the class went away.
  element.classList.add(name)
  setTimeout(() => element.classList.remove(name), ms)
}

/** Gus gets a fright. */
export function startle(gus: Element | null): void {
  pulse(gus, 'jump', 900)
  play('jump')
}
