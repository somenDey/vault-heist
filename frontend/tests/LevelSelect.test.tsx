import { render, screen } from '@testing-library/react'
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
    cleared: best !== null,
    briefing: 'Get the code.',
    openers: [],
    has_vault_code: true,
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
