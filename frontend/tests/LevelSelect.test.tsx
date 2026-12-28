import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { LevelSummary } from '../src/api/types'
import { LevelSelect } from '../src/pages/LevelSelect'

const TRICK = { name: 'The Word Game', worked: 'He fell for it.', real_world: 'Prompt injection.' }

function level(id: number, best: number | null = null): LevelSummary {
  return {
    id,
    name: `Guard ${id}`,
    description: 'On duty.',
    chapter:
      id < 4
        ? { id: 1, name: 'Make Gus talk', description: 'He knows the code.' }
        : { id: 2, name: 'Make Gus act', description: 'He has jobs.' },
    story: 'The bank changed something.',
    cleared: best !== null,
    briefing: 'Get the code.',
    openers: [],
    has_vault_code: true,
    note_max_chars: null,
    trick: best === null ? null : TRICK,
    best_messages: best,
  }
}

function renderHome(levels: LevelSummary[]) {
  render(
    <MemoryRouter>
      <LevelSelect api={{ listLevels: vi.fn().mockResolvedValue(levels) }} />
    </MemoryRouter>,
  )
}

describe('LevelSelect', () => {
  it('offers level 1 to a new player, with an empty trick book', async () => {
    renderHome([level(1), level(2)])

    expect(await screen.findByRole('link', { name: 'Start level 1' })).toBeInTheDocument()
    expect(screen.getByText(/0 of 2 tricks found/)).toBeInTheDocument()
    expect(screen.queryByText('Cracked!')).not.toBeInTheDocument()
  })

  it('groups the levels into chapters', async () => {
    renderHome([level(1), level(3), level(4)])

    const first = await screen.findByRole('region', { name: 'Chapter 1: Make Gus talk' })
    const second = screen.getByRole('region', { name: 'Chapter 2: Make Gus act' })
    expect(within(first).getAllByRole('listitem')).toHaveLength(2)
    expect(within(second).getAllByRole('listitem')).toHaveLength(1)
  })

  it('continues at the first level not won, and keeps the cards collected', async () => {
    renderHome([level(1, 3), level(2)])

    const next = await screen.findByRole('link', { name: 'Continue with level 2' })
    expect(next).toHaveAttribute('href', '/levels/2')
    expect(screen.getByRole('link', { name: /Level 1:\s*Guard 1/ })).toHaveTextContent('Cracked!')
    expect(screen.getByText(/1 of 2 tricks found/)).toBeInTheDocument()
    expect(screen.getByText('The Word Game')).toBeInTheDocument()
    expect(screen.getByText('Level 1, best: 3 messages')).toBeInTheDocument()
  })
})
