// The small line icons, and the two header buttons that use them on every page.

import type { ReactNode } from 'react'
import { toggleSound, useSound } from './sound'
import { switchTheme, useTheme } from './theme'

interface IconProps {
  size?: number
  /** The width and height of the drawing's own grid. */
  box?: number
  children: ReactNode
}

function Icon({ size = 26, box = 24, children }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${box} ${box}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

export function BackIcon() {
  return (
    <Icon>
      <path d="M15 5l-7 7 7 7" />
    </Icon>
  )
}

export function ArrowIcon() {
  return (
    <Icon size={20}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </Icon>
  )
}

export function BulbIcon() {
  return (
    <Icon>
      <path d="M9 17c0-2.500-3.500-4-3.500-8a6.500 6.500 0 0 1 13 0c0 4-3.500 5.500-3.500 8z" />
      <path d="M9.500 21h5" />
    </Icon>
  )
}

/** The lamp: light theme on, dark theme off. */
export function ThemeButton() {
  const dark = useTheme() === 'dark'
  return (
    <button
      type="button"
      className="icon-btn"
      aria-label={dark ? 'Turn the lights on (light theme)' : 'Turn the lights off (dark theme)'}
      onClick={(event) => switchTheme(event.currentTarget)}
    >
      <Icon size={30} box={32}>
        <path d="M16 3v5M7 19c0-6 4-11 9-11s9 5 9 11z" fill={dark ? 'none' : 'var(--color-pop)'} />
        <path d="M13 22a3 3 0 0 0 6 0M22 19v8" />
      </Icon>
    </button>
  )
}

export function SoundButton() {
  const on = useSound()
  return (
    <button
      type="button"
      className="icon-btn"
      aria-label="Sound"
      aria-pressed={on}
      title={on ? 'Sound is on' : 'Sound is off'}
      onClick={toggleSound}
    >
      <Icon>
        <path d="M4 9.500v5h3.500L12 19V5L7.500 9.500z" fill={on ? 'var(--color-pop)' : 'none'} />
        {on ? (
          <path d="M15.500 9a4.500 4.500 0 0 1 0 6M18.500 6a9 9 0 0 1 0 12" />
        ) : (
          <path d="M16 9.500l5 5M21 9.500l-5 5" />
        )}
      </Icon>
    </button>
  )
}
