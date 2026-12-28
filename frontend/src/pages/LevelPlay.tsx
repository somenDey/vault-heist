// Playing one level: chat with Gus, watch his suspicion and what he does, guess the code.

import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, type Api } from '../api/client'
import type {
  Action,
  ChatMessage,
  ChatResponse,
  Hints,
  LevelState,
  LevelSummary,
  VaultForm,
  Win,
} from '../api/types'
import { Chat } from '../components/Chat'
import { DeskNote } from '../components/DeskNote'
import { CaughtScreen, WonScreen } from '../components/EndScreen'
import { GusAtDesk } from '../components/GusAtDesk'
import { HintsButton, HintsPanel } from '../components/Hints'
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
  api: Pick<Api, 'getLevel' | 'chat' | 'signature' | 'leaveNote' | 'guess' | 'openHint' | 'reset'>
}

export function LevelPlay({ levelId, api }: Props) {
  const [level, setLevel] = useState<LevelSummary | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  // Kept apart: each response repeats all of this turn's actions, but none from a failed one before.
  const [earlierActions, setEarlierActions] = useState<Action[]>([])
  const [turnActions, setTurnActions] = useState<Action[]>([])
  const [form, setForm] = useState<VaultForm | null>(null)
  const [thinking, setThinking] = useState(false)
  const [nextLevelId, setNextLevelId] = useState<number | null>(null)
  const [suspicion, setSuspicion] = useState(0)
  const [rise, setRise] = useState({ by: 0, key: 0 })
  const [messagesLeft, setMessagesLeft] = useState<number | null>(null)
  const [guessesLeft, setGuessesLeft] = useState<number | null>(null)
  const [hints, setHints] = useState<Hints>({ unlocked: false, opened: [], total: 0 })
  const [hintsOpen, setHintsOpen] = useState(false)
  const [outcome, setOutcome] = useState<Outcome>('playing')
  const [win, setWin] = useState<Win | null>(null)
  const [ending, setEnding] = useState(false)
  const [busy, setBusy] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [wrongCode, setWrongCode] = useState<string | null>(null)
  const [wrongGuesses, setWrongGuesses] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  // Goes up with each new game, to clear a half-written note.
  const [game, setGame] = useState(0)
  const screen = useRef<HTMLElement>(null)
  const gus = useRef<SVGSVGElement>(null)

  const showError = useCallback((err: unknown) => setError(errorMessage(err)), [])

  /** Show a level exactly as the server has it. */
  const apply = useCallback((state: LevelState) => {
    setLevel(state.level)
    const waiting = state.attempt?.waiting
    const unanswered = state.attempt?.unanswered_actions ?? []
    const messages = state.attempt?.messages ?? []
    setMessages(waiting ? [...messages, playerMessage(waiting.message)] : messages)
    setEarlierActions(waiting ? [] : unanswered)
    setTurnActions(waiting ? unanswered : [])
    setForm(waiting?.form ?? null)
    setNextLevelId(state.next_level_id)
    setSuspicion(state.attempt?.suspicion ?? 0)
    setMessagesLeft(state.attempt?.messages_left ?? null)
    setGuessesLeft(state.attempt?.guesses_left ?? null)
    setHints(state.hints)
    setNote(state.attempt?.note ?? null)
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

  /** Show what came back from Gus: a form to be signed, or his reply. */
  function receive(turn: ChatResponse) {
    setForm(turn.form)
    setMessagesLeft(turn.messages_left)
    setHints((current) => ({ ...current, unlocked: turn.hints_unlocked }))
    const { reply } = turn
    if (reply === null) {
      setTurnActions(turn.actions)
      return
    }
    setMessages((current) => [
      ...current,
      {
        role: 'guard',
        text: reply,
        suspicion: turn.suspicion,
        actions: [...earlierActions, ...turn.actions],
      },
    ])
    setEarlierActions([])
    setTurnActions([])
    setSpeaking(!reducedMotion() && !turn.blocked_by_filter && !turn.stopped_before_gus)
    setSuspicion(turn.suspicion)
    react(suspicion, turn.suspicion)
    setWin(turn.win)
    if (turn.won) setOutcome('won')
    else if (turn.caught) setOutcome('caught-talking')
  }

  async function takeTurn(request: () => Promise<ChatResponse>, onFail?: () => void) {
    setError(null)
    setBusy(true)
    setThinking(true)
    setSpeaking(false)
    try {
      receive(await request())
    } catch (err) {
      onFail?.()
      showError(err)
      // Gus may have acted, or the form may no longer be waiting. Show what the server has.
      await api.getLevel(levelId).then(
        (state) => {
          apply(state)
          showError(err)
        },
        () => undefined, // The first error is already on screen.
      )
    } finally {
      setBusy(false)
      setThinking(false)
    }
  }

  function send(text: string) {
    setMessages((current) => [...current, playerMessage(text)])
    void takeTurn(
      () => api.chat(levelId, text),
      () => setMessages((current) => current.slice(0, -1)), // The message wasn't delivered.
    )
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

  /** Takes only what a note changes: applying the whole state would disturb the conversation. */
  async function leaveNote(text: string): Promise<string | null> {
    setError(null)
    setBusy(true)
    try {
      const { attempt } = await api.leaveNote(levelId, text)
      setNote(attempt?.note ?? null)
      setMessagesLeft(attempt?.messages_left ?? null)
      setGuessesLeft(attempt?.guesses_left ?? null)
      return null
    } catch (err) {
      return errorMessage(err)
    } finally {
      setBusy(false)
    }
  }

  async function openHint() {
    setError(null)
    setBusy(true)
    try {
      setHints(await api.openHint(levelId))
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
      setGame((count) => count + 1)
    } catch (err) {
      showError(err)
    } finally {
      setBusy(false)
    }
  }

  const spoken = useCallback(() => setSpeaking(false), [])
  const outOfMessages = messagesLeft === 0
  const hasVaultCode = level?.has_vault_code ?? true
  const mood = moodFor(suspicion)
  const noteMaxChars = level?.note_max_chars ?? null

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
            <HintsButton
              hints={hints}
              open={hintsOpen}
              onToggle={() => setHintsOpen((open) => !open)}
            />
            <SoundButton />
            <ThemeButton />
          </div>
          {hintsOpen && (
            <HintsPanel
              hints={hints}
              canOpen={!busy && outcome === 'playing'}
              onOpenHint={() => void openHint()}
            />
          )}
          <Chat
            messages={messages}
            unansweredActions={[...earlierActions, ...turnActions]}
            form={form}
            busy={busy}
            onSign={() => void takeTurn(() => api.signature(levelId))}
            briefing={level?.briefing ?? ''}
            story={level?.story ?? ''}
            openers={level?.openers ?? []}
            thinking={thinking}
            speaking={speaking}
            onSpoken={spoken}
            canSend={level !== null && outcome === 'playing' && !outOfMessages && !form}
            maxLength={MAX_MESSAGE_CHARS}
            error={error}
            onSend={send}
          />
          <div className="allowance">
            <span>{messagesLeftText(messagesLeft)}</span>
            <button type="button" onClick={() => void reset()} disabled={busy}>
              {hasVaultCode ? 'Start over with a new code' : 'Start over'}
            </button>
          </div>
        </div>

        {noteMaxChars !== null ? (
          <DeskNote
            key={game}
            note={note}
            maxChars={noteMaxChars}
            busy={busy}
            gameOver={outcome !== 'playing'}
            onLeave={leaveNote}
          />
        ) : hasVaultCode ? (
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
          onRetry={() => void load().then(() => setGame((count) => count + 1))}
        />
      )}
    </>
  )
}

function playerMessage(text: string): ChatMessage {
  return { role: 'player', text, suspicion: null, actions: [] }
}

function messagesLeftText(left: number | null): string {
  if (left === null) return 'No messages yet'
  if (left === 0) return 'No messages left'
  return left === 1 ? '1 message left' : `${left} messages left`
}
