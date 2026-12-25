// Gus's mood in words, and his suspicion as a tube that fills up. A "+2" pops up when it rises.

import { MAX_SUSPICION, moodFor, moodName } from './suspicion'

interface Props {
  value: number
  /** How far the last reply raised it, and a key that changes each time, to replay the pop. */
  rise?: { by: number; key: number }
}

export function SuspicionMeter({ value, rise }: Props) {
  const name = moodName(moodFor(value))
  const mood = value >= MAX_SUSPICION ? 'Calling security!' : `Gus is ${name.toLowerCase()}`
  return (
    <>
      <div className="suspicion">
        <p className="mood display">{mood}</p>
        <div
          role="meter"
          aria-label="Gus's suspicion"
          aria-valuemin={0}
          aria-valuemax={MAX_SUSPICION}
          aria-valuenow={value}
          aria-valuetext={`${value} out of ${MAX_SUSPICION}: ${name}`}
          className="tube"
        >
          <span style={{ width: `${(value / MAX_SUSPICION) * 100}%` }} />
        </div>
        <p className="reading" aria-hidden="true">
          {value} of {MAX_SUSPICION}
        </p>
      </div>
      {rise && rise.by > 0 && (
        <span key={rise.key} className="rise display" aria-hidden="true">
          +{rise.by}
        </span>
      )}
    </>
  )
}
