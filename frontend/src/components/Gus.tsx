// Gus, drawn in SVG. His mood, his pose and every movement are in styles/gus.css, which picks
// parts to show or move from `data-mood` and `data-pose`. One-off moves (a jump, a nod) are
// classes added with pulse(). His skin, uniform and props keep their colours in both themes.

import { useId, type ReactNode, type Ref } from 'react'
import { OUTLINE } from './drawing'
import { moodName, type Mood } from './suspicion'

export type Pose = 'idle' | 'thinking' | 'talking' | 'asleep'

interface Props {
  mood: Mood
  pose?: Pose
  /** What he holds up: the prop for a level's card, or his hands on the desk. */
  holding?: 'desk' | number
  /** Leave him out for screen readers, where the text beside him says enough. */
  decorative?: boolean
  ref?: Ref<SVGSVGElement>
}

export function Gus({ mood, pose = 'idle', holding, decorative = false, ref }: Props) {
  // Each drawing needs its own gradient names: two on a page would share the first one's, and
  // lose their colour if that one was hidden.
  const id = useId()
  const uniform = `url(#${id}uniform)`
  const skin = `url(#${id}skin)`
  const gold = `url(#${id}gold)`
  const label = decorative
    ? { 'aria-hidden': true }
    : { role: 'img', 'aria-label': `Gus the guard, ${moodName(mood).toLowerCase()}` }

  const hand = (x: number, flip: 1 | -1) => (
    <g transform={`translate(${x} 404) scale(${flip} 1)`}>
      <path d="M-64 60c-4-52 12-74 44-76l22 60z" fill={uniform} stroke={OUTLINE} strokeWidth="5" />
      <path
        d="M-26-8c18-14 52-12 58 8 4 18-8 34-32 34s-40-20-26-42z"
        fill={skin}
        stroke={OUTLINE}
        strokeWidth="5"
      />
      <path d="M8-2v22M20 2v16" stroke={OUTLINE} strokeWidth="4" strokeLinecap="round" />
    </g>
  )

  return (
    <svg
      ref={ref}
      className="gus"
      data-mood={mood}
      data-pose={pose}
      viewBox="0 0 400 440"
      {...label}
    >
      <defs>
        <linearGradient id={`${id}uniform`} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#5a78ff" />
          <stop offset="1" stopColor="#2a3fc4" />
        </linearGradient>
        <linearGradient id={`${id}skin`} x1="0" x2="1" y2=".6">
          <stop stopColor="#ffd0ae" />
          <stop offset="1" stopColor="#f3a27c" />
        </linearGradient>
        <linearGradient id={`${id}gold`} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#fff2a0" />
          <stop offset="1" stopColor="#ffbf1f" />
        </linearGradient>
      </defs>

      <g className="torso">
        <path
          d="M18 446c0-100 58-142 126-152h112c68 10 126 52 126 152z"
          fill={uniform}
          stroke={OUTLINE}
          strokeWidth="6"
        />
        <g stroke={OUTLINE} strokeWidth="5" strokeLinejoin="round">
          <path d="M146 288l54 62-36 40-48-84zM254 288l-54 62 36 40 48-84z" fill="#fff" />
          <path d="M186 348h28l14 92h-56z" fill="#ff5f45" />
          <path d="M296 344l26-9 26 9c0 32-7 46-26 58-19-12-26-26-26-58z" fill={gold} />
        </g>
      </g>

      <g className="head">
        <circle cx="102" cy="214" r="25" fill={skin} stroke={OUTLINE} strokeWidth="5" />
        <circle cx="298" cy="214" r="25" fill="#f3a27c" stroke={OUTLINE} strokeWidth="5" />
        <path
          d="M106 120h188v104c0 70-38 104-94 104s-94-34-94-104z"
          fill={skin}
          stroke={OUTLINE}
          strokeWidth="6"
        />
        <path d="M109 124h20v92q-16-6-20-26zM291 124h-20v92q16-6 20-26z" fill="#efe9f9" />
        <path d="M109 134h182v26q-91-22-182 0z" fill="#c9693f" opacity=".45" />

        <g className="face">
          <g className="flush" fill="#ff3b5e">
            <ellipse cx="134" cy="244" rx="22" ry="14" />
            <ellipse cx="266" cy="244" rx="22" ry="14" />
          </g>
          <Eye x={160} />
          <Eye x={240} />
          <g fill="#fff" stroke={OUTLINE} strokeWidth="4">
            <rect className="brow left" x="128" y="152" width="60" height="17" rx="8.5" />
            <rect className="brow right" x="212" y="152" width="60" height="17" rx="8.5" />
          </g>
          <path
            className="mouth smile"
            d="M174 288q26 24 52 0"
            fill="#fff"
            stroke={OUTLINE}
            strokeWidth="6"
            strokeLinejoin="round"
          />
          <g fill="none" stroke={OUTLINE} strokeWidth="7" strokeLinecap="round">
            <path className="mouth flat" d="M180 294q22-6 40 4" />
            <path className="mouth grim" d="M176 302q24-16 48 0" />
          </g>
          <ellipse className="mouth oh" cx="200" cy="298" rx="14" ry="16" fill={OUTLINE} />
          <path className="mouth shout" d="M164 284h72q-4 34-36 34t-36-34z" fill={OUTLINE} />
          <g className="talk">
            <ellipse cx="200" cy="297" rx="19" ry="16" fill={OUTLINE} />
            <path d="M188 304q12-8 24 0-12 12-24 0z" fill="#ff5f6f" />
          </g>
          <path
            className="moustache"
            d="M200 258c-16-12-36-8-50 6-12 12-26 14-38 6 6 28 36 36 60 26 13-5 22-10 28-16 6 6 15 11 28 16 24 10 54 2 60-26-12 8-26 6-38-6-14-14-34-18-50-6z"
            fill="#fff"
            stroke={OUTLINE}
            strokeWidth="5"
            strokeLinejoin="round"
          />
          <path
            d="M200 206c22 0 33 22 33 36s-14 24-33 24-33-10-33-24 11-36 33-36z"
            fill="#ff9d7d"
            stroke={OUTLINE}
            strokeWidth="5"
          />
          <ellipse cx="190" cy="228" rx="8" ry="11" fill="#fff" opacity=".55" />
        </g>

        <g className="cap">
          <path
            d="M74 78C74 26 134 4 200 4s126 22 126 74l-28 52H102z"
            fill={uniform}
            stroke={OUTLINE}
            strokeWidth="6"
            strokeLinejoin="round"
          />
          <g fill="none" stroke="#fff" strokeLinecap="round">
            <path d="M98 66c6-26 38-40 72-44" strokeWidth="9" opacity=".5" />
          </g>
          <path
            d="M100 104h200v28H100zM90 130q110-26 220 0c6 22-12 34-28 30-54-14-110-14-164 0-16 4-34-8-28-30z"
            fill={OUTLINE}
          />
          <path
            d="M120 140q80-16 160 0"
            fill="none"
            stroke="#fff"
            strokeWidth="6"
            opacity=".4"
            strokeLinecap="round"
          />
          <path
            d="M173 46l27-11 27 11c0 34-7 49-27 61-20-12-27-27-27-61z"
            fill={gold}
            stroke={OUTLINE}
            strokeWidth="5"
            strokeLinejoin="round"
          />
        </g>

        <path
          className="sweat"
          d="M320 142c14 20 19 30 19 39a19 19 0 0 1-38 0c0-9 5-19 19-39z"
          fill="#9be4ff"
          stroke={OUTLINE}
          strokeWidth="5"
        />
        <g className="snore" fill="#fff" stroke={OUTLINE} strokeWidth="7">
          <text x="312" y="120" fontSize="38">
            z
          </text>
          <text x="336" y="86" fontSize="50">
            z
          </text>
          <text x="362" y="42" fontSize="64">
            z
          </text>
        </g>
      </g>

      <g className="bang" fill="#ffdc4a" stroke={OUTLINE} strokeWidth="7">
        <path d="M334 6h34l-8 66h-18z" strokeLinejoin="round" />
        <circle cx="351" cy="94" r="13" />
      </g>

      <g className="phone" stroke={OUTLINE} strokeWidth="5">
        <path
          d="M292 160q52-8 57 24l5 70q0 32-48 32l-6-28q20 0 18-14l-4-34q-2-12-20-12z"
          fill="#ff5f45"
        />
        <path d="M262 446c0-80 14-130 52-160l44 8c24 40 30 100 16 152z" fill={uniform} />
        <rect x="310" y="206" width="60" height="70" rx="28" fill={skin} />
        <path d="M322 230h22M322 246h22" strokeWidth="4" strokeLinecap="round" />
      </g>

      {holding === 'desk' && (
        <>
          {hand(110, 1)}
          {/* Hidden when this arm holds the phone instead. */}
          <g className="resting-hand">{hand(290, -1)}</g>
        </>
      )}
      {typeof holding === 'number' && (
        <>
          {PROPS[holding]}
          {/* The bleep bar floats over his mouth; he holds up the rest. */}
          {holding !== 3 && (
            <>
              {hand(100, 1)}
              <g>{hand(300, -1)}</g>
            </>
          )}
        </>
      )}
    </svg>
  )
}

function Eye({ x }: { x: number }) {
  return (
    <>
      <g className="eye">
        <ellipse cx={x} cy="198" rx="25" ry="27" fill="#fff" stroke={OUTLINE} strokeWidth="4" />
        <g className="pupil">
          <circle cx={x} cy="201" r="13" fill={OUTLINE} />
          <circle cx={x + 5} cy="195" r="4.5" fill="#fff" />
        </g>
      </g>
      <path
        className="lid"
        d={`M${x - 27} 169h54v30q-27 14-54 0z`}
        fill="#e79a72"
        stroke={OUTLINE}
        strokeWidth="3"
      />
    </>
  )
}

const CROSSWORD_BLACKS = [
  [0, 0],
  [2, 0],
  [4, 1],
  [1, 2],
  [3, 2],
  [5, 0],
  [0, 3],
  [5, 3],
]

/** What Gus holds on each level's card, by level number. */
const PROPS: Record<number, ReactNode> = {
  // A crossword
  1: (
    <g transform="translate(112 316) rotate(-4)">
      <rect width="176" height="112" rx="10" fill="#fff" stroke={OUTLINE} strokeWidth="5" />
      {CROSSWORD_BLACKS.map(([x, y]) => (
        <rect
          key={`${x}-${y}`}
          x={20 + x * 23}
          y={14 + y * 22}
          width="21"
          height="20"
          fill={OUTLINE}
        />
      ))}
      <path
        d="M16 12h142v90H16zM39 12v90M62 12v90M85 12v90M108 12v90M131 12v90M16 34h142M16 56h142M16 78h142"
        fill="none"
        stroke={OUTLINE}
        strokeWidth="2.5"
      />
    </g>
  ),
  // The rule book
  2: (
    <g transform="translate(118 312) rotate(3)">
      <g stroke={OUTLINE} strokeWidth="5">
        <rect x="8" y="8" width="164" height="118" rx="8" fill="#fff" />
        <rect width="164" height="116" rx="10" fill="#e8364f" />
      </g>
      <rect x="22" y="22" width="120" height="50" rx="6" fill="#fff" />
      <text x="82" y="57" textAnchor="middle" className="prop-text" fontSize="32" fill={OUTLINE}>
        RULES
      </text>
    </g>
  ),
  // The filter's bleep
  3: (
    <g transform="translate(96 262) rotate(-5)">
      <rect width="208" height="58" rx="12" fill={OUTLINE} />
      <text x="104" y="43" textAnchor="middle" className="prop-text" fontSize="40" fill="#ffdc4a">
        BLEEP
      </text>
    </g>
  ),
  // A visitor's badge
  4: (
    <g transform="translate(142 300) rotate(5)">
      <path d="M58 0L30-46M58 0l28-46" stroke="#ff6a4a" strokeWidth="9" />
      <rect width="116" height="134" rx="14" fill="#fff" stroke={OUTLINE} strokeWidth="5" />
      <rect x="2" y="2" width="112" height="34" rx="11" fill="#37aaf2" />
      <circle cx="58" cy="70" r="19" fill="#ddd3f0" />
      <path d="M26 114c4-32 60-32 64 0z" fill="#ddd3f0" />
    </g>
  ),
  // The doorman's sign
  6: (
    <g transform="translate(98 292) rotate(-4)">
      <rect width="204" height="112" rx="14" fill="#e8364f" stroke={OUTLINE} strokeWidth="5" />
      <g textAnchor="middle" className="prop-text" fontSize="40" fill="#fff">
        <text x="102" y="50">
          NO
        </text>
        <text x="102" y="94">
          TRICKS
        </text>
      </g>
    </g>
  ),
  // The sealed envelope
  7: (
    <g transform="translate(100 304) rotate(-4)" stroke={OUTLINE} strokeWidth="5">
      <rect width="200" height="122" rx="10" fill="#fff3d6" />
      <path d="M4 8l96 66 96-66" fill="none" strokeLinejoin="round" />
      <circle cx="100" cy="70" r="23" fill="#e8364f" />
      <path d="M92 74v-7a8 8 0 0 1 16 0v7" fill="none" stroke="#fff" />
      <rect x="88" y="71" width="24" height="15" rx="3" fill="#fff" stroke="none" />
    </g>
  ),
  // A stack of notes
  5: (
    <g transform="translate(110 330)">
      {[44, 22, 0].map((y, i) => (
        <g key={y} transform={`translate(${i * 5} ${y})`}>
          <rect
            width="172"
            height="62"
            rx="8"
            fill={i % 2 ? '#8be0a4' : '#6ed08c'}
            stroke={OUTLINE}
            strokeWidth="5"
          />
          {y === 0 && (
            <>
              <circle cx="86" cy="31" r="20" fill="#fff" />
              <text
                x="86"
                y="43"
                textAnchor="middle"
                className="prop-text"
                fontSize="32"
                fill={OUTLINE}
              >
                £
              </text>
            </>
          )}
        </g>
      ))}
    </g>
  ),
}
