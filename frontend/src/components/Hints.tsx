// The level's hints: a light bulb button in the header, and the panel it opens above the chat.

import { useEffect, useRef } from 'react'
import type { Hints } from '../api/types'
import { BulbIcon } from './Icons'

const PANEL_ID = 'hints'

interface ButtonProps {
  hints: Hints
  open: boolean
  onToggle: () => void
}

/** Turns yellow while there's a hint the player could open. */
export function HintsButton({ hints, open, onToggle }: ButtonProps) {
  const ready = hints.unlocked && hints.opened.length < hints.total
  return (
    <>
      <button
        type="button"
        className={`icon-btn hints-btn ${ready ? 'ready' : ''}`}
        aria-label={ready ? 'Hints, one is ready' : 'Hints'}
        title="Hints"
        aria-expanded={open}
        aria-controls={PANEL_ID}
        onClick={onToggle}
      >
        <BulbIcon />
      </button>
      <span className="sr-only" role="status">
        {ready && hints.opened.length === 0 && 'You can open a hint now.'}
      </span>
    </>
  )
}

interface PanelProps {
  hints: Hints
  /** False while something else is under way, or the attempt is over. */
  canOpen: boolean
  onOpenHint: () => void
}

export function HintsPanel({ hints, canOpen, onOpenHint }: PanelProps) {
  const { unlocked, opened, total } = hints
  const list = useRef<HTMLOListElement>(null)
  useEffect(() => {
    // On a small screen the list scrolls, so start at the first line of the newest hint.
    const newest = list.current?.lastElementChild
    if (list.current && newest instanceof HTMLElement) {
      list.current.scrollTop = newest.offsetTop - list.current.offsetTop
    }
  }, [opened.length])

  return (
    <section id={PANEL_ID} className="hints" aria-labelledby="hints-title">
      <div className="hints-head">
        <h2 id="hints-title">Hints</h2>
        {unlocked && opened.length < total && (
          <button type="button" className="btn btn-pop" onClick={onOpenHint} disabled={!canOpen}>
            Show hint {opened.length + 1} of {total}
          </button>
        )}
      </div>
      {!unlocked && <p>They unlock after a few more messages, or once Gus has caught you.</p>}
      {unlocked && opened.length === 0 && (
        <p>From a small nudge to nearly the answer. Free to use.</p>
      )}
      <ol ref={list} aria-live="polite">
        {opened.map((hint) => (
          <li key={hint}>{hint}</li>
        ))}
      </ol>
    </section>
  )
}
