// Gus's eyes follow the pointer, and the words as the player types them.

import { reducedMotion } from './motion'

const clamp = (value: number) => Math.max(-1, Math.min(1, value)).toFixed(2)

/** Turn every Gus on the page towards a point. The CSS moves his pupils and face. */
function lookAt(x: number, y: number): void {
  for (const gus of document.querySelectorAll<SVGElement>('.gus')) {
    const box = gus.getBoundingClientRect()
    if (box.bottom < 0 || box.top > innerHeight) continue
    gus.style.setProperty('--look-x', clamp((x - box.x - box.width / 2) / 320))
    gus.style.setProperty('--look-y', clamp((y - box.y - box.height * 0.45) / 260))
  }
}

/** Call once, when the app starts. */
export function startGaze(): void {
  if (reducedMotion()) return
  let waiting = false
  addEventListener('pointermove', (event) => {
    if (waiting) return // At most one look per frame.
    waiting = true
    requestAnimationFrame(() => {
      waiting = false
      lookAt(event.clientX, event.clientY)
    })
  })
  addEventListener('input', (event) => {
    if (!(event.target instanceof HTMLInputElement)) return
    const box = event.target.getBoundingClientRect()
    lookAt(box.x + Math.min(box.width, event.target.value.length * 9), box.y)
  })
}
