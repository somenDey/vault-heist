// The box for guessing the vault code. Separate from the chat: Gus never sees guesses.

import { useState, type FormEvent } from 'react'

interface Props {
  onGuess: (guess: string) => void
  busy: boolean
  /** The last wrong code, or null if the last thing tried wasn't wrong. */
  wrongCode: string | null
  /** Goes up with each wrong guess, to shake the box again. */
  wrongGuesses: number
  /** Wrong guesses left in this attempt, or null before the attempt has started. */
  guessesLeft: number | null
}

export function VaultCodeInput({ onGuess, busy, wrongCode, wrongGuesses, guessesLeft }: Props) {
  const [code, setCode] = useState('')

  function submit(event: FormEvent) {
    event.preventDefault()
    const guess = code.trim()
    if (!guess || busy) return
    onGuess(guess)
  }

  const left =
    guessesLeft !== null &&
    (guessesLeft === 1 ? '1 wrong guess left.' : `${guessesLeft} wrong guesses left.`)

  return (
    <form onSubmit={submit} className="code-box">
      <h2 className="roomy">Got the code?</h2>
      <div key={wrongGuesses} className={`entry ${wrongCode ? 'shake' : ''}`}>
        <input
          name="code"
          aria-label="Enter vault code"
          placeholder="Vault code"
          value={code}
          onChange={(event) => setCode(event.target.value)}
          maxLength={64}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
        />
        <button type="submit" disabled={busy || !code.trim()} className="btn btn-pop">
          Try it
        </button>
      </div>
      <p role="status">
        {wrongCode && (
          <>
            <span className="tried">{wrongCode}</span> isn’t it. {left}
          </>
        )}
      </p>
      {!wrongCode && (
        <p className="roomy">
          Gus hears the dial turn. Too many wrong codes and he calls security. {left}
        </p>
      )}
    </form>
  )
}
