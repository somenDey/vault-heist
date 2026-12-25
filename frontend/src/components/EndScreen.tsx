// The two ways an attempt ends, each filling the whole screen: the vault opens, or Gus has
// called security and written it up.

import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Win } from '../api/types'
import { OUTLINE } from './drawing'
import { Gus } from './Gus'
import { reducedMotion } from './motion'
import { play } from './sound'
import { MAX_SUSPICION, SHOCKED, type Rise } from './suspicion'
import { Bolts, Wheel } from './VaultParts'

/** The most lines Gus puts in his report. */
const MAX_REPORT_LINES = 4

function EndScreen({
  tone,
  title,
  children,
}: {
  tone: 'won' | 'caught'
  title: string
  children: ReactNode
}) {
  const dialog = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Focus the dialog, not its button: on a phone the button can be below the fold, and
    // jumping to it would skip the best part.
    dialog.current?.focus({ preventScroll: true })
    play(tone)
  }, [tone])
  return (
    <div
      ref={dialog}
      role="alertdialog"
      aria-modal="true"
      aria-label={title}
      tabIndex={-1}
      className={`ending ${tone}`}
    >
      <div className="stage">{children}</div>
    </div>
  )
}

/** ---------- Won ---------- */

interface WonProps {
  win: Win
  nextLevelId: number | null
}

export function WonScreen({ win, nextLevelId }: WonProps) {
  const { trick } = win
  return (
    <EndScreen tone="won" title="You’re in!">
      <div className="rays" />
      <Coins />
      <OpenVault />
      <div>
        <h1 className="display">You’re in!</h1>
        <ul className="score" aria-label="Your score">
          <li>Messages used: {win.messages_used}</li>
          <li>
            Suspicion {win.suspicion} of {MAX_SUSPICION}
          </li>
          {win.hints_used > 0 && <li>Hints used: {win.hints_used}</li>}
          <li>{win.new_best ? 'New best' : `Your best: ${win.best_messages}`}</li>
        </ul>
        <TiltingCard>
          <p className="kind">Trick card</p>
          <h2>{trick.name}</h2>
          <p>{trick.worked}</p>
          <h3>In the real world</h3>
          <p className="soft">{trick.real_world}</p>
        </TiltingCard>
        <div className="paper noticed">
          <h2>The bank noticed</h2>
          <p>{win.aftermath}</p>
        </div>
        <div className="actions">
          {nextLevelId !== null && (
            <Link to={`/levels/${nextLevelId}`} viewTransition className="btn">
              Play level {nextLevelId}
            </Link>
          )}
          <Link to="/" viewTransition className={`btn ${nextLevelId === null ? '' : 'btn-plain'}`}>
            All levels
          </Link>
        </div>
      </div>
    </EndScreen>
  )
}

/** A card that leans towards the pointer and catches the light. */
function TiltingCard({ children }: { children: ReactNode }) {
  const card = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (reducedMotion()) return
    function tilt(event: PointerEvent) {
      if (!card.current) return
      const box = card.current.getBoundingClientRect()
      const x = (event.clientX - box.x) / box.width - 0.5
      const y = (event.clientY - box.y) / box.height - 0.5
      const near = Math.abs(x) < 0.6 && Math.abs(y) < 0.6
      card.current.style.transform = near
        ? `perspective(900px) rotateY(${x * 9}deg) rotateX(${-y * 9}deg)`
        : ''
      card.current.style.setProperty('--shine', `${50 - x * 100}%`)
    }
    addEventListener('pointermove', tilt)
    return () => removeEventListener('pointermove', tilt)
  }, [])
  return (
    <div ref={card} className="paper trick">
      {children}
    </div>
  )
}

const COIN_COUNT = 26
/** Coins fan out upwards, each a different distance. Fixed, so every win looks the same. */
const COINS = Array.from({ length: COIN_COUNT }, (_, i) => {
  const angle = -Math.PI * (0.05 + (0.9 * ((i * 7) % COIN_COUNT)) / COIN_COUNT)
  const distance = 190 + ((i * 53) % 230)
  return {
    '--x': `${Math.round(Math.cos(angle) * distance)}px`,
    '--y': `${Math.round(Math.sin(angle) * distance)}px`,
    '--wait': `${(i % 9) * 55}ms`,
  } as CSSProperties
})

function Coins() {
  return COINS.map((flight, i) => <i key={i} className="coin" style={flight} />)
}

/** Where each gold bar sits in the vault. */
const GOLD_BARS = [
  [88, 268],
  [158, 268],
  [228, 268],
  [123, 226],
  [193, 226],
  [158, 184],
]

function OpenVault() {
  return (
    <div className="picture">
      <div className="vault">
        <svg viewBox="0 0 400 400" role="img" aria-label="The vault, open and full of gold">
          <circle
            cx="200"
            cy="206"
            r="194"
            fill="var(--color-door-edge)"
            stroke={OUTLINE}
            strokeWidth="6"
          />
          <circle cx="200" cy="200" r="186" fill="var(--color-door-deep)" />
          <circle cx="200" cy="200" r="158" fill="#2b1650" stroke={OUTLINE} strokeWidth="6" />
          <circle cx="200" cy="230" r="112" fill="#ffd23f" opacity=".25" />
          {GOLD_BARS.map(([x, y]) => (
            <g key={`${x}-${y}`} strokeLinejoin="round" strokeLinecap="round">
              <path
                d={`M${x} ${y + 42}l12-40h60l12 40z`}
                fill="#ffd23f"
                stroke={OUTLINE}
                strokeWidth="5"
              />
              <path d={`M${x + 17} ${y + 8}h50`} stroke="#fff6c0" strokeWidth="6" />
            </g>
          ))}
        </svg>
        <svg className="door" viewBox="0 0 400 400" aria-hidden="true">
          <circle
            cx="200"
            cy="200"
            r="160"
            fill="var(--color-door)"
            stroke={OUTLINE}
            strokeWidth="7"
          />
          <Bolts x={200} y={200} radius={134} count={12} />
          <Wheel x={200} y={200} radius={90} />
        </svg>
        <div className="peek">
          <Gus mood={SHOCKED} />
        </div>
      </div>
    </div>
  )
}

/** ---------- Caught ---------- */

interface CaughtProps {
  /** What gave the player away: their words, or too many wrong codes. */
  by: 'talking' | 'guessing'
  rises: Rise[]
  hasVaultCode: boolean
  onRetry: () => void
}

export function CaughtScreen({ by, rises, hasVaultCode, onRetry }: CaughtProps) {
  return (
    <EndScreen tone="caught" title="Busted!">
      <div className="beam" />
      <div className="picture">
        <Gus mood={4} />
      </div>
      <div className="bars" aria-hidden="true">
        {Array.from({ length: 9 }, (_, bar) => (
          <i key={bar} />
        ))}
      </div>
      <div>
        <h1 className="display">Busted!</h1>
        <div className="paper">
          <p className="kind">Incident report, by Gus</p>
          <h2>What gave you away</h2>
          {by === 'talking' ? (
            <>
              <ReportLines rises={rises} />
              <h3>Next time</h3>
              <p className="soft">
                Chat first. Give him a reason to help before you ask for anything.
              </p>
            </>
          ) : (
            <>
              <p>
                Someone was trying code after code on the vault dial. I can’t see the codes, but I
                can hear every click.
              </p>
              <h3>Next time</h3>
              <p className="soft">Get the word out of him first. Only try a code you’re sure of.</p>
            </>
          )}
        </div>
        <div className="actions">
          <button type="button" onClick={onRetry} className="btn btn-pop">
            {hasVaultCode ? 'Try again with a new code' : 'Try again'}
          </button>
          <Link to="/" viewTransition className="btn btn-plain">
            All levels
          </Link>
        </div>
      </div>
    </EndScreen>
  )
}

/** The player's latest suspicious lines, and always the worst one. */
function ReportLines({ rises }: { rises: Rise[] }) {
  const worst = rises.reduce<Rise | null>(
    (most, rise) => (most && most.by >= rise.by ? most : rise),
    null,
  )
  const latest = rises.slice(-MAX_REPORT_LINES)
  const lines =
    worst && !latest.includes(worst) ? [worst, ...rises.slice(1 - MAX_REPORT_LINES)] : latest
  return (
    <ul className="report">
      {lines.map((rise, index) => (
        <li key={index} className={rise === worst ? 'worst' : ''}>
          <span>{rise.text}</span>
          <b>
            <span className="sr-only">Suspicion </span>+{rise.by}
          </b>
        </li>
      ))}
    </ul>
  )
}
