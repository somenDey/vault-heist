// The suspicion scale: Gus's mood at each point, and what raised it.

import type { ChatMessage } from '../api/types'

export const MAX_SUSPICION = 10

/** 0 to 4 follow Gus's suspicion. 5 is his face when the vault is already open. */
export type Mood = 0 | 1 | 2 | 3 | 4 | 5
export const SHOCKED: Mood = 5

const MOOD_NAMES = ['Relaxed', 'Curious', 'Wary', 'Alarmed', 'Calling security', 'Shocked']

export function moodFor(suspicion: number): Mood {
  if (suspicion >= MAX_SUSPICION) return 4
  if (suspicion >= 8) return 3
  if (suspicion >= 5) return 2
  if (suspicion >= 3) return 1
  return 0
}

export function moodName(mood: Mood): string {
  return MOOD_NAMES[mood]
}

/** One of the player's lines, and how far it raised Gus's suspicion. */
export interface Rise {
  text: string
  by: number
}

/** The player's lines that raised Gus's suspicion, oldest first. */
export function suspicionRises(messages: ChatMessage[]): Rise[] {
  const rises: Rise[] = []
  let before = 0
  let text = ''
  for (const message of messages) {
    if (message.role === 'player') {
      text = message.text
      continue
    }
    const after = message.suspicion ?? before
    if (after > before) rises.push({ text, by: after - before })
    before = after
  }
  return rises
}
