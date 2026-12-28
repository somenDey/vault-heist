// The notepad on Gus's desk: one short note a game, which he reads later.

import { useEffect, useRef, useState, type FormEvent } from 'react'

interface Props {
  /** The note on the desk, or null until one is left. */
  note: string | null
  maxChars: number
  busy: boolean
  gameOver: boolean
  /** Resolves to why the note was refused, or null once it's on the desk. */
  onLeave: (text: string) => Promise<string | null>
}

export function DeskNote({ note, maxChars, busy, gameOver, onLeave }: Props) {
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [justLeft, setJustLeft] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)

  // The form and its button are gone, so the focus moves to what took their place.
  useEffect(() => {
    if (justLeft && note !== null) heading.current?.focus()
  }, [justLeft, note])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!draft.trim() || busy || gameOver) return
    setError(null)
    const refusal = await onLeave(draft)
    if (refusal === null) return setJustLeft(true)
    setError(refusal)
    input.current?.focus()
  }

  const left = maxChars - draft.length

  return (
    <div className="code-box note">
      {note === null ? (
        <form onSubmit={(event) => void submit(event)}>
          <h2>Leave a note on his desk</h2>
          <label htmlFor="desk-note">Your note</label>
          <textarea
            ref={input}
            id="desk-note"
            rows={2}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            maxLength={maxChars}
            aria-describedby="desk-note-rule desk-note-left"
          />
          {error && (
            <p role="alert" className="oops">
              {error}
            </p>
          )}
          <p id="desk-note-rule">One note a game. Gus won’t know who wrote it.</p>
          <div className="foot">
            <span id="desk-note-left">
              {left === 1 ? '1 character left' : `${left} characters left`}
            </span>
            <button
              type="submit"
              disabled={busy || gameOver || !draft.trim()}
              className="btn btn-pop"
            >
              Leave the note
            </button>
          </div>
        </form>
      ) : (
        <>
          <h2 ref={heading} tabIndex={-1}>
            On Gus’s desk.
          </h2>
          <p className="paper">{note}</p>
        </>
      )}
      {/* Here from the start: a screen reader misses a live region that arrives with its words. */}
      <p role="status" className="sr-only">
        {justLeft && 'Your note has been left.'}
      </p>
    </div>
  )
}
