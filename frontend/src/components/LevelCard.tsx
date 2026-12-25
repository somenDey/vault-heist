// One level on the home page: Gus in that level's mood, holding a clue to what it's about.

import type { CSSProperties } from 'react'
import { Link } from 'react-router'
import type { LevelSummary } from '../api/types'
import { Gus } from './Gus'
import { ArrowIcon } from './Icons'
import type { Mood } from './suspicion'

/** Later levels are guarded by a crosser Gus. */
const CARD_MOODS: Mood[] = [0, 1, 2, 3, 3]

interface Props {
  level: LevelSummary
  /** True while this card is being opened: its Gus glides to his desk on the next page. */
  opening: boolean
  onOpen: () => void
}

export function LevelCard({ level, opening, onOpen }: Props) {
  const wall = (level.id - 1) % 5
  const colours = {
    '--wall': `var(--color-mood-${wall})`,
    '--wall-deep': `var(--color-mood-${wall}-deep)`,
  } as CSSProperties
  return (
    <li>
      <Link
        to={`/levels/${level.id}`}
        viewTransition
        onClick={onOpen}
        className={`tile ${opening ? 'opening' : ''}`}
        style={colours}
      >
        <span className="room">
          <span className="number display" aria-hidden="true">
            {level.id}
          </span>
          <Gus mood={CARD_MOODS[level.id - 1] ?? 3} holding={level.id} decorative />
          {level.cleared && <span className="stamp display">Cracked!</span>}
        </span>
        <span className="about">
          <span className="name">
            <span className="sr-only">Level {level.id}: </span>
            {level.name}
          </span>
          <span className="description">{level.description}</span>
          <span className="play">
            {level.cleared ? 'Play again' : 'Play'}
            <ArrowIcon />
          </span>
        </span>
      </Link>
    </li>
  )
}
