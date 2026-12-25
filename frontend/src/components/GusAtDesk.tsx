// Gus at his desk: the vault behind him, his lamp and mug in front. Poke him and he jumps.
// Leave him alone for a while and he nods off.

import { useEffect, useRef, useState, type Ref } from 'react'
import { OUTLINE } from './drawing'
import { Gus, type Pose } from './Gus'
import { startle } from './motion'
import type { Mood } from './suspicion'
import { Bolts, Wheel } from './VaultParts'

const NAP_AFTER_MS = 9000
/** The vault's wheel turns this far for each point of suspicion. */
const WHEEL_DEGREES = 60

interface Props {
  mood: Mood
  suspicion?: number
  pose?: Pose
  /** False while he's too worried, or too busy, to doze. */
  canNap?: boolean
  /** Gus himself, so the page can make him jump or nod. */
  gusRef?: Ref<SVGSVGElement>
}

export function GusAtDesk({ mood, suspicion = 0, pose = 'idle', canNap = true, gusRef }: Props) {
  const button = useRef<HTMLButtonElement>(null)
  const asleep = useNap(canNap && pose === 'idle', () => startle(findGus()))

  function findGus(): SVGSVGElement | null {
    return button.current?.querySelector<SVGSVGElement>('.gus') ?? null
  }

  return (
    <button
      ref={button}
      type="button"
      aria-label="Poke Gus"
      className="poke"
      onClick={() => startle(findGus())}
    >
      <svg className="desk-scene" viewBox="0 0 600 560">
        <circle
          cx="300"
          cy="300"
          r="262"
          fill="var(--color-door-edge)"
          stroke={OUTLINE}
          strokeWidth="7"
        />
        <circle cx="300" cy="294" r="248" fill="var(--color-door-deep)" />
        <circle
          cx="300"
          cy="294"
          r="190"
          fill="var(--color-door)"
          stroke={OUTLINE}
          strokeWidth="5"
        />
        <Bolts x={300} y={294} radius={220} count={16} />
        <g opacity=".9">
          <Wheel x={300} y={294} radius={152} turn={suspicion * WHEEL_DEGREES} />
        </g>
        <svg x="92" y="102" width="416" height="458" viewBox="0 0 400 440" overflow="visible">
          <Gus ref={gusRef} mood={mood} pose={asleep ? 'asleep' : pose} holding="desk" />
        </svg>
        <DeskLamp />
        <Mug />
      </svg>
    </button>
  )
}

/** True once nothing has happened on the page for a while. Any movement wakes him. */
function useNap(allowed: boolean, onWake: () => void): boolean {
  const [asleep, setAsleep] = useState(false)
  const wake = useRef(onWake)
  useEffect(() => {
    wake.current = onWake
  })

  useEffect(() => {
    if (!allowed) return
    let sleeping = false
    let timer = 0
    function restart() {
      clearTimeout(timer)
      timer = window.setTimeout(() => {
        sleeping = true
        setAsleep(true)
      }, NAP_AFTER_MS)
      if (!sleeping) return
      sleeping = false
      setAsleep(false)
      wake.current()
    }
    restart()
    const events = ['pointermove', 'pointerdown', 'keydown'] as const
    for (const name of events) addEventListener(name, restart)
    return () => {
      clearTimeout(timer)
      setAsleep(false)
      for (const name of events) removeEventListener(name, restart)
    }
  }, [allowed])

  return asleep
}

function DeskLamp() {
  const arm = 'M52 540L34 420l62-66'
  return (
    <g stroke={OUTLINE} strokeWidth="5" strokeLinejoin="round">
      <path d="M10 560h92l-10-20H20z" fill="#ff6a4a" />
      <g fill="none" strokeLinecap="round">
        <path d={arm} strokeWidth="13" />
        <path d={arm} stroke="#ff6a4a" />
      </g>
      <path d="M68 332l62 50c14-44-26-82-62-50z" fill="#ff6a4a" />
      <circle cx="108" cy="372" r="15" fill="#fff6c4" />
    </g>
  )
}

function Mug() {
  const handle = 'M572 498h12a17 17 0 0 1 0 36h-12'
  return (
    <>
      <path
        className="steam"
        d="M536 462q-12-14 0-28t0-28M560 466q-12-14 0-28t0-28"
        fill="none"
        stroke="#fff"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <g fill="none">
        <path d={handle} stroke={OUTLINE} strokeWidth="13" />
        <path d={handle} stroke="#fff" strokeWidth="4" />
      </g>
      <path
        d="M514 482h64v66q0 12-12 12h-40q-12 0-12-12z"
        fill="#fff"
        stroke={OUTLINE}
        strokeWidth="5"
      />
      <path
        d="M534 512l12 14 14-22"
        fill="none"
        stroke="#ff6a4a"
        strokeWidth="7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </>
  )
}
