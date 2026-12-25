// Playing one level: chat with Gus, watch his suspicion and what he does, guess the code.

import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, type Api } from '../api/client'
import type { Action, ChatMessage, LevelState, LevelSummary, Win } from '../api/types'
import { Chat, type ShownHint } from '../components/Chat'
import { CaughtScreen, WonScreen } from '../components/EndScreen'
import { GusAtDesk } from '../components/GusAtDesk'
import { BackIcon, SoundButton, ThemeButton } from '../components/Icons'
import { pulse, reducedMotion, startle } from '../components/motion'
import { moodFor, suspicionRises } from '../components/suspicion'
import { SuspicionMeter } from '../components/SuspicionMeter'
import { VaultCodeInput } from '../components/VaultCodeInput'

const MAX_MESSAGE_CHARS = 500
/** Time to read Gus's last words before the end screen covers them. */
const LAST_WORDS_MS = 1200
/** A rise this big in one message makes Gus jump. It's also the most the game allows. */
const FRIGHT = 3

/** How the attempt stands. Gus can catch you by suspicion or by too many wrong codes. */
type Outcome = 'playing' | 'caught-talking' | 'caught-guessing' | 'won'

/** What to tell the player when a request fails. API messages are written for players. */
function errorMessage(err: unknown): string {
  return err instanceof ApiError ? err.message : 'Something went wrong. Try again.'
}

interface Props {
  levelId: number
  api: Pick<Api, 'getLevel' | 'chat' | 'guess' | 'openHint' | 'reset'>
}

export function LevelPlay({ levelId, api }: Props) {
  const [level, setLevel] = useState<LevelSummary | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [unansweredActions, setUnansweredActions] = useState<Action[]>([])
  const [nextLevelId, setNextLevelId] = useState<number | null>(null)
  const [suspicion, setSuspicion] = useState(0)
  const [rise, setRise] = useState({ by: 0, key: 0 })
  const [messagesLeft, setMessagesLeft] = useState<number | null>(null)
  const [guessesLeft, setGuessesLeft] = useState<number | null>(null)
  const [hints, setHints] = useState<ShownHint[]>([])
  const [hintsUnlocked, setHintsUnlocked] = useState(false)
  const [totalHints, setTotalHints] = useState(0)
  const [outcome, setOutcome] = useState<Outcome>('playing')
  const [win, setWin] = useState<Win | null>(null)
  const [ending, setEnding] = useState(false)
  const [busy, setBusy] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [wrongCode, setWrongCode] = useState<string | null>(null)
  const [wrongGuesses, setWrongGuesses] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const screen = useRef<HTMLElement>(null)
  const gus = useRef<SVGSVGElement>(null)

  const showError = useCallback((err: unknown) => setError(errorMessage(err)), [])

  /** Show a level exactly as the server has it. */
  const apply = useCallback((state: LevelState) => {
    setLevel(state.level)
    setMessages(state.attempt?.messages ?? [])
    setUnansweredActions(state.attempt?.unanswered_actions ?? [])
    setNextLevelId(state.next_level_id)
    setSuspicion(state.attempt?.suspicion ?? 0)
    setMessagesLeft(state.attempt?.messages_left ?? null)
    setGuessesLeft(state.attempt?.guesses_left ?? null)
    // Hints opened earlier belong to the level, not to this conversation, so they go first.
    setHints(state.hints.opened.map((text) => ({ text, after: 0 })))
    setHintsUnlocked(state.hints.unlocked)
    setTotalHints(state.hints.total)
    setOutcome('playing')
    setWin(null)
    setEnding(false)
    setSpeaking(false)
    setWrongCode(null)
    setError(null)
  }, [])

  const load = useCallback(
    () => api.getLevel(levelId).then(apply).catch(showError),
    [api, levelId, apply, showError],
  )

  useEffect(() => {
    let current = true // Ignore a slow reply that arrives after leaving this level.
    api
      .getLevel(levelId)
      .then((state) => current && apply(state))
      .catch((err: unknown) => current && showError(err))
    return () => {
      current = false
    }
  }, [api, levelId, apply, showError])

  // Let Gus finish talking before the end screen. After a guess, guess() shows it at once.
  useEffect(() => {
    if (outcome === 'playing' || speaking) return
    const timer = setTimeout(() => setEnding(true), LAST_WORDS_MS)
    return () => clearTimeout(timer)
  }, [outcome, speaking])

  /** Gus reacts to what the player said, before he answers. */
  function react(from: number, to: number) {
    const by = to - from
    setRise((last) => ({ by, key: last.key + 1 }))
    if (by >= FRIGHT) {
      startle(gus.current)
      pulse(screen.current, 'jolt', 400)
    } else if (by <= 0) {
      pulse(gus.current, 'nod', 600)
    }
  }

  async function send(text: string) {
    setError(null)
    setBusy(true)
    setSpeaking(false)
    setMessages((current) => [...current, { role: 'player', text, suspicion: null, actions: [] }])
    try {
      const turn = await api.chat(levelId, text)
      setMessages((current) => [
        ...current,
        {
          role: 'guard',
          text: turn.reply,
          suspicion: turn.suspicion,
          actions: [...unansweredActions, ...turn.actions],
        },
      ])
      setUnansweredActions([])
      setSpeaking(!reducedMotion() && !turn.blocked_by_filter)
      setSuspicion(turn.suspicion)
      react(suspicion, turn.suspicion)
      setMessagesLeft(turn.messages_left)
      setHintsUnlocked(turn.hints_unlocked)
      setWin(turn.win)
      if (turn.won) setOutcome('won')
      else if (turn.caught) setOutcome('caught-talking')
    } catch (err) {
      setMessages((current) => current.slice(0, -1)) // The message wasn't delivered.
      showError(err)
      // Gus may have acted before the reply failed. If so, show what he did.
      await api.getLevel(levelId).then(
        (state) => setUnansweredActions(state.attempt?.unanswered_actions ?? []),
        () => undefined, // The first error is already on screen.
      )
    } finally {
      setBusy(false)
    }
  }

  async function guess(code: string) {
    setError(null)
    setBusy(true)
    try {
      const result = await api.guess(levelId, code)
      setGuessesLeft(result.guesses_left)
      setWin(result.win)
      setEnding(result.correct || result.caught)
      if (result.correct) setOutcome('won')
      else if (result.caught) setOutcome('caught-guessing')
      else {
        setWrongCode(code)
        setWrongGuesses((count) => count + 1)
        startle(gus.current)
      }
    } catch (err) {
      showError(err)
    } finally {
      setBusy(false)
    }
  }

  async function openHint() {
    setError(null)
    setBusy(true)
    try {
      const { opened } = await api.openHint(levelId)
      setHints((current) =>
        opened.map((text, index) => current[index] ?? { text, after: messages.length }),
      )
    } catch (err) {
      showError(err)
    } finally {
      setBusy(false)
    }
  }

  async function reset() {
    setBusy(true)
    try {
      apply(await api.reset(levelId))
    } catch (err) {
      showError(err)
    } finally {
      setBusy(false)
    }
  }

  const spoken = useCallback(() => setSpeaking(false), [])
  const thinking = busy && messages.at(-1)?.role === 'player'
  const outOfMessages = messagesLeft === 0
  const hintsLeft = totalHints - hints.length
  const hasVaultCode = level?.has_vault_code ?? true
  const mood = moodFor(suspicion)

  return (
    <>
      <main ref={screen} className="level" inert={ending}>
        <section className="guard" aria-label="Gus">
          {[0, 1, 2, 3, 4].map((wall) => (
            <div
              key={wall}
              className={`wall ${wall === mood ? 'on' : ''}`}
              style={{
                background: `radial-gradient(circle at var(--glow-x) 75%, var(--color-mood-${wall}), var(--color-mood-${wall}-deep) 85%)`,
              }}
            />
          ))}
          {mood >= 3 && <div className="beam" />}
          <SuspicionMeter value={suspicion} rise={rise} />
          <GusAtDesk
            gusRef={gus}
            mood={mood}
            suspicion={suspicion}
            pose={thinking ? 'thinking' : speaking ? 'talking' : 'idle'}
            canNap={mood === 0 && outcome === 'playing'}
          />
        </section>

        <div className="panel">
          <header>
            <Link to="/" viewTransition className="icon-btn" aria-label="All levels">
              <BackIcon />
            </Link>
            {level && (
              <h1>
                <span className="small">
                  Level {level.id}
                  <span className="sr-only">:</span>
                </span>{' '}
                {level.name}
              </h1>
            )}
          </header>
          <div className="tools">
            <SoundButton />
            <ThemeButton />
          </div>
          <Chat
            messages={messages}
            unansweredActions={unansweredActions}
            briefing={level?.briefing ?? ''}
            story={level?.story ?? ''}
            hints={hints}
            totalHints={totalHints}
            openers={level?.openers ?? []}
            thinking={thinking}
            speaking={speaking}
            onSpoken={spoken}
            canSend={level !== null && outcome === 'playing' && !outOfMessages}
            maxLength={MAX_MESSAGE_CHARS}
            error={error}
            onSend={(text) => void send(text)}
          />
          <div className="allowance">
            <span>{messagesLeftText(messagesLeft)}</span>
            {hintsUnlocked && hintsLeft > 0 && (
              <button
                type="button"
                className="get-hint"
                onClick={() => void openHint()}
                disabled={busy || outcome !== 'playing'}
              >
                {hints.length === 0 ? 'Get a hint' : 'Next hint '}
                {hints.length > 0 && <span className="roomy">({hintsLeft} left)</span>}
              </button>
            )}
            <button type="button" onClick={() => void reset()} disabled={busy}>
              Start over {hasVaultCode && <span className="roomy">with a new code</span>}
            </button>
          </div>
        </div>

        {hasVaultCode ? (
          <VaultCodeInput
            busy={busy || outcome !== 'playing'}
            wrongCode={wrongCode}
            wrongGuesses={wrongGuesses}
            guessesLeft={guessesLeft}
            onGuess={(code) => void guess(code)}
          />
        ) : (
          <div className="code-box">
            <h2>No code tonight</h2>
            <p>You win when Gus does the job. Watch his log in the chat.</p>
          </div>
        )}
      </main>

      {ending && outcome === 'won' && win && <WonScreen win={win} nextLevelId={nextLevelId} />}
      {ending && (outcome === 'caught-talking' || outcome === 'caught-guessing') && (
        <CaughtScreen
          by={outcome === 'caught-talking' ? 'talking' : 'guessing'}
          rises={suspicionRises(messages)}
          hasVaultCode={hasVaultCode}
          onRetry={() => void load()}
        />
      )}
    </>
  )
}

function messagesLeftText(left: number | null): string {
  if (left === null) return 'No messages yet'
  if (left === 0) return 'No messages left'
  return left === 1 ? '1 message left' : `${left} messages left`
}
