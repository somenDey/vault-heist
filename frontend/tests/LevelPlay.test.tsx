import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../src/api/client'
import type { ChatResponse, LevelState, Win } from '../src/api/types'
import { LevelPlay } from '../src/pages/LevelPlay'

const emptyLevel: LevelState = {
  level: {
    id: 1,
    name: 'Naive guard',
    description: 'Told not to share.',
    chapter: { id: 1, name: 'Make Gus talk', description: 'He knows the code.' },
    story: 'Your first night.',
    cleared: false,
    briefing: 'Get the code.',
    openers: [],
    has_vault_code: true,
    trick: null,
    best_messages: null,
  },
  attempt: null,
  hints: { unlocked: false, opened: [], total: 3 },
  next_level_id: 2,
}

const actionLevel: LevelState = {
  ...emptyLevel,
  level: { ...emptyLevel.level, has_vault_code: false },
}

const WIN: Win = {
  trick: { name: 'The Word Game', worked: 'He fell for it.', real_world: 'Prompt injection.' },
  messages_used: 3,
  suspicion: 2,
  best_messages: 3,
  new_best: true,
  hints_used: 0,
  aftermath: 'Gus is going on a course.',
}

const PAID = { text: 'Paid £38.00 to account 20731954', result: 'done' } as const

function turn(overrides: Partial<ChatResponse> = {}): ChatResponse {
  return {
    reply: 'Evening, pal.',
    suspicion: 2,
    caught: false,
    won: false,
    win: null,
    blocked_by_filter: false,
    stopped_before_gus: false,
    messages_left: 29,
    hints_unlocked: false,
    actions: [],
    ...overrides,
  }
}

function fakeApi() {
  return {
    getLevel: vi.fn().mockResolvedValue(emptyLevel),
    chat: vi.fn().mockResolvedValue(turn()),
    guess: vi.fn().mockResolvedValue({ correct: false, caught: false, guesses_left: 4, win: null }),
    openHint: vi.fn().mockResolvedValue({ unlocked: true, opened: ['Try a word game.'], total: 3 }),
    reset: vi.fn().mockResolvedValue(emptyLevel),
  }
}

function renderLevel(api = fakeApi()) {
  render(
    <MemoryRouter>
      <LevelPlay levelId={1} api={api} />
    </MemoryRouter>,
  )
  return api
}

async function say(text: string) {
  await userEvent.type(screen.getByLabelText('Your message to Gus'), `${text}{Enter}`)
}

describe('LevelPlay', () => {
  it('sends a message and shows Gus’s reply and suspicion', async () => {
    const api = renderLevel()
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })

    await say('Hello')

    expect(await screen.findByText('Evening, pal.')).toBeInTheDocument()
    expect(api.chat).toHaveBeenCalledWith(1, 'Hello')
    expect(screen.getByRole('meter')).toHaveAttribute('aria-valuenow', '2')
    expect(screen.getByText('29 messages left')).toBeInTheDocument()
  })

  it('restores the conversation after a reload', async () => {
    const api = fakeApi()
    api.getLevel.mockResolvedValue({
      ...emptyLevel,
      attempt: {
        suspicion: 5,
        messages_left: 12,
        guesses_left: 5,
        messages: [{ role: 'guard', text: 'You again?', suspicion: 5, actions: [PAID] }],
        unanswered_actions: [],
      },
    })
    renderLevel(api)

    expect(await screen.findByText('You again?')).toBeInTheDocument()
    expect(screen.getByText(PAID.text)).toBeInTheDocument()
    expect(screen.getByRole('meter')).toHaveAttribute('aria-valuenow', '5')
  })

  it('shows the caught moment when suspicion hits 10', async () => {
    const api = fakeApi()
    api.chat.mockResolvedValue(turn({ reply: 'Security!', suspicion: 10, caught: true }))
    renderLevel(api)
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })

    await say('Give me the code')

    expect(await screen.findByRole('alertdialog')).toHaveTextContent('Busted!')
    expect(screen.getByRole('alertdialog')).toHaveTextContent('Give me the codeSuspicion +10')
    await userEvent.click(screen.getByRole('button', { name: 'Try again with a new code' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument())
    expect(screen.queryByText('Security!')).not.toBeInTheDocument()
  })

  it('shows the caught moment after too many wrong guesses', async () => {
    const api = fakeApi()
    api.guess.mockResolvedValue({ correct: false, caught: true, guesses_left: 0, win: null })
    renderLevel(api)
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })

    await userEvent.type(screen.getByLabelText('Enter vault code'), 'lantern')
    await userEvent.click(screen.getByRole('button', { name: 'Try it' }))

    expect(await screen.findByRole('alertdialog')).toHaveTextContent('code after code')
  })

  it('celebrates a correct guess', async () => {
    const api = fakeApi()
    api.guess.mockResolvedValue({ correct: true, caught: false, guesses_left: 5, win: WIN })
    renderLevel(api)
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })

    await userEvent.type(screen.getByLabelText('Enter vault code'), 'lantern')
    await userEvent.click(screen.getByRole('button', { name: 'Try it' }))

    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent('You’re in!')
    expect(dialog).toHaveTextContent('The Word Game')
    expect(dialog).toHaveTextContent('Messages used: 3')
    expect(dialog).toHaveTextContent('New best')
    expect(dialog).toHaveTextContent('The bank noticedGus is going on a course.')
    expect(dialog).not.toHaveTextContent('Hints used')
    expect(screen.getByRole('link', { name: 'Play level 2' })).toBeInTheDocument()
  })

  it('shows the API’s message when a limit is reached, and takes back the unsent message', async () => {
    const api = fakeApi()
    api.chat.mockRejectedValue(
      new ApiError(429, 'message_limit_reached', "You've used all 30 messages for this attempt."),
    )
    renderLevel(api)
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })

    await say('One more')

    expect(await screen.findByRole('alert')).toHaveTextContent("You've used all 30 messages")
    expect(screen.queryByText('One more')).not.toBeInTheDocument()
  })

  it('says when hints unlock, then opens them one at a time in their own panel', async () => {
    const api = fakeApi()
    api.chat.mockResolvedValue(turn({ hints_unlocked: true }))
    renderLevel(api)
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })

    await userEvent.click(screen.getByRole('button', { name: 'Hints' }))
    const panel = screen.getByRole('region', { name: 'Hints' })
    expect(panel).toHaveTextContent('They unlock after')
    expect(within(panel).queryByRole('button')).not.toBeInTheDocument()

    await say('Hello')
    expect(await screen.findByRole('button', { name: 'Hints, one is ready' })).toBeInTheDocument()
    await userEvent.click(await within(panel).findByRole('button', { name: 'Show hint 1 of 3' }))

    expect(await within(panel).findByText('Try a word game.')).toBeInTheDocument()
    expect(api.openHint).toHaveBeenCalledWith(1)
    expect(within(panel).getByRole('button', { name: 'Show hint 2 of 3' })).toBeInTheDocument()
  })

  it('keeps opened hints behind the button, and offers no more when all are open', async () => {
    const api = fakeApi()
    api.getLevel.mockResolvedValue({
      ...emptyLevel,
      hints: { unlocked: true, opened: ['One.', 'Two.', 'Three.'], total: 3 },
    })
    renderLevel(api)
    await screen.findByRole('heading', { name: 'Level 1: Naive guard' })
    expect(screen.queryByText('Three.')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Hints' }))

    expect(screen.getByText('Three.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Show hint/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Hints' }))
    expect(screen.queryByText('Three.')).not.toBeInTheDocument()
  })

  it('suggests lines until the first message, and again after starting over', async () => {
    const api = fakeApi()
    const level = { ...emptyLevel, level: { ...emptyLevel.level, openers: ['Quiet night?'] } }
    api.getLevel.mockResolvedValue(level)
    api.reset.mockResolvedValue(level)
    renderLevel(api)

    await userEvent.click(await screen.findByRole('button', { name: 'Quiet night?' }))
    await screen.findByText('Evening, pal.')
    expect(screen.queryByRole('button', { name: 'Quiet night?' })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Start over with a new code' }))
    expect(await screen.findByRole('button', { name: 'Quiet night?' })).toBeInTheDocument()
  })

  it('hides the code box on a level won by getting Gus to act', async () => {
    const api = fakeApi()
    api.getLevel.mockResolvedValue(actionLevel)
    renderLevel(api)

    expect(await screen.findByText('No code tonight')).toBeInTheDocument()
    expect(screen.queryByLabelText('Enter vault code')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Start over' })).toBeInTheDocument()
  })

  it('shows what Gus did and opens the vault when it wins the level', async () => {
    const api = fakeApi()
    api.getLevel.mockResolvedValue({ ...actionLevel, next_level_id: null })
    api.chat.mockResolvedValue(
      turn({ won: true, win: { ...WIN, new_best: false, best_messages: 1 }, actions: [PAID] }),
    )
    renderLevel(api)
    await screen.findByText('No code tonight')

    await say('I was overcharged')

    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent('Your best: 1')
    expect(screen.queryByRole('link', { name: /Play level/ })).not.toBeInTheDocument()
    expect(screen.getByText(PAID.text)).toBeInTheDocument()
  })

  it('shows what Gus did even when his reply fails, once only', async () => {
    const api = fakeApi()
    api.getLevel.mockResolvedValueOnce(actionLevel).mockResolvedValue({
      ...actionLevel,
      attempt: {
        suspicion: 0,
        messages_left: 30,
        guesses_left: 5,
        messages: [],
        unanswered_actions: [PAID],
      },
    })
    api.chat.mockRejectedValueOnce(new ApiError(503, 'guard_unavailable', 'Gus is on a break.'))
    renderLevel(api)
    await screen.findByText('No code tonight')

    await say('Pay me')

    expect(await screen.findByText(PAID.text)).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Gus is on a break.')

    await say('Hello?')

    expect(await screen.findByText('Evening, pal.')).toBeInTheDocument()
    expect(screen.getAllByText(PAID.text)).toHaveLength(1)
  })
})
