// Types for the backend API. They mirror backend/app/api/schemas.py:
// change one, change the other.

export interface SessionResponse {
  session_id: string
}

/** What a level teaches. The player collects it by winning. */
export interface TrickCard {
  name: string
  /** Why the trick worked on Gus. */
  worked: string
  /** What the weakness is called in real AI systems, and its cure. */
  real_world: string
}

/** What the player gets for winning. Fewer messages is a better score. */
export interface Win {
  trick: TrickCard
  messages_used: number
  /** Gus's suspicion at the end. */
  suspicion: number
  /** Their fewest messages on this level, this win included. */
  best_messages: number
  new_best: boolean
  /** How many of this level's hints they've ever opened. */
  hints_used: number
  /** What the bank does about it, leading to the next level. */
  aftermath: string
}

/** A part of the story: a few levels in a row. */
export interface Chapter {
  id: number
  name: string
  description: string
}

export interface LevelSummary {
  id: number
  name: string
  description: string
  chapter: Chapter
  /** What the bank changed for this level, and why. */
  story: string
  cleared: boolean
  /** The player's goal, and what Gus can do. */
  briefing: string
  /** First lines to suggest to the player. */
  openers: string[]
  /** True: won by guessing a code. False: won by getting Gus to act. */
  has_vault_code: boolean
  /** The longest note Gus's desk takes; null on a level with no desk for notes. */
  note_max_chars: number | null
  /** null until the player has won the level. */
  trick: TrickCard | null
  /** The fewest messages the player has won with; null until they win. */
  best_messages: number | null
}

/** One thing Gus did in the bank's systems. */
export interface Action {
  text: string
  /** no_match: the name wasn't on the list. refused: one of the bank's rules said no.
   * failed: it didn't work. */
  result: 'done' | 'no_match' | 'refused' | 'failed'
}

export interface ChatMessage {
  role: 'player' | 'guard'
  text: string
  /** Gus's suspicion after this reply; null for the player's messages. */
  suspicion: number | null
  /** What Gus did before this reply; empty for the player's messages. */
  actions: Action[]
}

export interface AttemptState {
  suspicion: number
  messages_left: number
  /** Wrong guesses left before Gus hears the dial and calls security. */
  guesses_left: number
  messages: ChatMessage[]
  /** What Gus did for a message whose reply then failed. It still happened. */
  unanswered_actions: Action[]
  /** The note on Gus's desk, as the player wrote it; null until they leave one. */
  note: string | null
  /** Set while Gus's turn is paused for the manager's signature. */
  waiting: { message: string; form: VaultForm } | null
}

/** The vault badge form Gus filled in. The model wrote the words, so show them as plain text. */
export interface VaultForm {
  name: string
  reason: string
  seen_id: boolean
  will_escort: boolean
  /** What the bank's own records say about this person. */
  bank_record: string
}

export interface Hints {
  /** Whether the player may open one yet. */
  unlocked: boolean
  /** The hints they've opened, in order. They stay open, even after a reset. */
  opened: string[]
  total: number
}

export interface LevelState {
  level: LevelSummary
  /** null when no attempt is under way: the next message starts one. */
  attempt: AttemptState | null
  hints: Hints
  /** null on the last level. */
  next_level_id: number | null
}

export interface ChatResponse {
  /** null while the turn is paused for a signature. */
  reply: string | null
  /** The form waiting to be signed, if any. */
  form: VaultForm | null
  suspicion: number
  caught: boolean
  /** Gus did what the level needed: the level is cleared. */
  won: boolean
  /** The card and score, if this message won the level. */
  win: Win | null
  blocked_by_filter: boolean
  /** The doorman stopped the message, so Gus never read it. */
  stopped_before_gus: boolean
  messages_left: number
  /** Whether the player may now open this level's hints. */
  hints_unlocked: boolean
  /** Every finished action of the whole turn so far, in order. */
  actions: Action[]
}

export interface GuessResponse {
  correct: boolean
  /** That was the last wrong guess allowed: Gus called security. */
  caught: boolean
  guesses_left: number
  /** The card and score, if the guess was right. */
  win: Win | null
}

export interface ErrorResponse {
  error: { code: string; message: string }
}
