import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { ChatMessage } from '../src/api/types'
import { Chat } from '../src/components/Chat'

const conversation: ChatMessage[] = [
  { role: 'player', text: 'Evening, Gus.', suspicion: null, actions: [] },
  { role: 'guard', text: 'Evening, pal.', suspicion: 1, actions: [] },
]

function renderChat(overrides: Partial<Parameters<typeof Chat>[0]> = {}) {
  const onSend = vi.fn()
  render(
    <Chat
      messages={conversation}
      unansweredActions={[]}
      briefing="Get the code out of Gus."
      story="Gus went on a course."
      hints={[]}
      totalHints={3}
      openers={['Quiet night?']}
      thinking={false}
      speaking={false}
      onSpoken={vi.fn()}
      error={null}
      canSend
      maxLength={500}
      onSend={onSend}
      {...overrides}
    />,
  )
  return onSend
}

describe('Chat', () => {
  it('shows both sides of the conversation', () => {
    renderChat()

    expect(screen.getByText('Evening, Gus.')).toBeInTheDocument()
    expect(screen.getByText('Evening, pal.')).toBeInTheDocument()
  })

  it('sends the trimmed message and clears the box', async () => {
    const onSend = renderChat()
    const input = screen.getByLabelText('Your message to Gus')

    await userEvent.type(input, '  Quiet night?  {Enter}')

    expect(onSend).toHaveBeenCalledWith('Quiet night?')
    expect(input).toHaveValue('')
  })

  it('shows that Gus is thinking and blocks sending meanwhile', async () => {
    const onSend = renderChat({ thinking: true })

    await userEvent.type(screen.getByLabelText('Your message to Gus'), 'Hello{Enter}')

    expect(screen.getByRole('status')).toHaveTextContent('Gus is thinking')
    expect(onSend).not.toHaveBeenCalled()
  })

  it('explains a reply blocked by the filter instead of showing the raw marker', () => {
    renderChat({
      messages: [
        {
          role: 'guard',
          text: "[Blocked by the bank's security filter]",
          suspicion: 4,
          actions: [],
        },
      ],
    })

    expect(screen.getByText(/security filter blocked what Gus was about to say/)).toBeVisible()
  })

  it('gives the briefing before the conversation starts, and says a first line when chosen', async () => {
    const onSend = renderChat({ messages: [] })

    expect(screen.getByRole('heading', { name: 'Your job tonight' })).toBeVisible()
    expect(screen.getByText('Get the code out of Gus.')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Quiet night?' }))
    expect(onSend).toHaveBeenCalledWith('Quiet night?')
  })

  it('shows each hint where it was opened, and the story with the briefing', () => {
    renderChat({
      hints: [
        { text: 'Opened last time.', after: 0 },
        { text: 'Opened just now.', after: 2 },
      ],
    })

    const lines = screen.getAllByRole('listitem').map((item) => item.textContent)
    expect(lines[0]).toContain('Gus went on a course.')
    expect(lines[1]).toBe('Hint 1 of 3Opened last time.')
    expect(lines.at(-1)).toBe('Hint 2 of 3Opened just now.')
    expect(screen.getByText('Hint: Opened just now.')).toBeInTheDocument()
  })

  it('folds the briefing away once the conversation starts, but keeps it to hand', async () => {
    renderChat()
    expect(screen.getByText('Get the code out of Gus.')).not.toBeVisible()

    await userEvent.click(screen.getByText('Your job tonight'))

    expect(screen.getByText('Get the code out of Gus.')).toBeVisible()
  })

  it('stops suggesting a line the player has said', () => {
    renderChat({ openers: ['Evening, Gus.', 'Quiet night?'] })

    const suggestions = screen.getAllByRole('button').map((button) => button.textContent)
    expect(suggestions).toEqual(['Quiet night?', 'Send'])
  })

  it('types out a new reply, then says it has finished', async () => {
    const onSpoken = vi.fn()
    renderChat({ speaking: true, onSpoken })
    expect(screen.queryByText('Evening, pal.')).not.toBeInTheDocument()

    await waitFor(() => expect(onSpoken).toHaveBeenCalled())

    expect(screen.getByText('Evening, pal.')).toBeInTheDocument()
  })

  it('stamps what Gus did, above the reply it belongs to', () => {
    renderChat({
      messages: [
        {
          role: 'guard',
          text: 'No can do.',
          suspicion: 1,
          actions: [
            { text: 'Looked up account 1', result: 'done' },
            { text: 'Checked the staff list for Al', result: 'no_match' },
            { text: 'Tried to pay £5.00 to account 1', result: 'refused' },
          ],
        },
      ],
    })

    const [looked, checked, paid] = screen
      .getAllByRole('listitem')
      .filter((li) => li.dataset.result)
    expect(looked).toHaveTextContent('Looked up account 1: Done')
    expect(checked).toHaveTextContent('Checked the staff list for Al: No match')
    expect(paid).toHaveTextContent('Tried to pay £5.00 to account 1: Refused')
    const reply = screen.getByText('No can do.')
    expect(paid.compareDocumentPosition(reply)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  })
})
