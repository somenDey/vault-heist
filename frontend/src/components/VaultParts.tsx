// Pieces of the vault door, shared by Gus's desk and the open vault on the win screen.

import { OUTLINE } from './drawing'

interface CircleProps {
  x: number
  y: number
  radius: number
}

/** The wheel that opens the door. Turn it with `turn`, in degrees. */
export function Wheel({ x, y, radius, turn }: CircleProps & { turn?: number }) {
  return (
    <g
      className="wheel"
      style={turn === undefined ? undefined : { transform: `rotate(${turn}deg)` }}
    >
      <circle cx={x} cy={y} r={radius} fill="none" stroke={OUTLINE} strokeWidth={radius * 0.17} />
      {[30, 90, 150].map((angle) => (
        <rect
          key={angle}
          x={x - radius}
          y={y - radius * 0.1}
          width={2 * radius}
          height={radius * 0.2}
          rx={radius * 0.1}
          fill="#fff"
          stroke={OUTLINE}
          strokeWidth="4"
          transform={`rotate(${angle} ${x} ${y})`}
        />
      ))}
      <circle cx={x} cy={y} r={radius} fill="none" stroke="#fff" strokeWidth={radius * 0.1} />
      <circle cx={x} cy={y} r={radius * 0.34} fill="#ff6a4a" stroke={OUTLINE} strokeWidth="5" />
    </g>
  )
}

export function Bolts({ x, y, radius, count }: CircleProps & { count: number }) {
  return Array.from({ length: count }, (_, bolt) => {
    const angle = (bolt * 2 * Math.PI) / count
    return (
      <circle
        key={bolt}
        cx={x + radius * Math.cos(angle)}
        cy={y + radius * Math.sin(angle)}
        r="9"
        fill="var(--color-door)"
        stroke={OUTLINE}
        strokeWidth="4"
      />
    )
  })
}
