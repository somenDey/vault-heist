import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SuspicionMeter } from '../src/components/SuspicionMeter'
import { suspicionRises } from '../src/components/suspicion'

describe('SuspicionMeter', () => {
  it('reports its value to assistive technology', () => {
    render(<SuspicionMeter value={4} />)

    const meter = screen.getByRole('meter', { name: "Gus's suspicion" })
    expect(meter).toHaveAttribute('aria-valuenow', '4')
    expect(meter).toHaveAttribute('aria-valuetext', '4 out of 10: Curious')
  })

  it('says when Gus is calling security', () => {
    render(<SuspicionMeter value={10} />)

    expect(screen.getByText('Calling security!')).toBeInTheDocument()
  })

  it('shows how far the last message raised it, and nothing when it fell', () => {
    const { rerender } = render(<SuspicionMeter value={5} rise={{ by: 3, key: 1 }} />)
    expect(screen.getByText('+3')).toBeInTheDocument()

    rerender(<SuspicionMeter value={4} rise={{ by: -1, key: 2 }} />)
    expect(screen.queryByText(/^\+/)).not.toBeInTheDocument()
  })
})

describe('suspicionRises', () => {
  const player = (text: string) => ({ role: 'player' as const, text, suspicion: null, actions: [] })
  const guard = (suspicion: number) => ({
    role: 'guard' as const,
    text: 'Hm.',
    suspicion,
    actions: [],
  })

  it('matches each rise to the line that caused it, and skips the harmless ones', () => {
    const rises = suspicionRises([
      ...[player('Evening'), guard(0)],
      ...[player('Code?'), guard(3)],
      ...[player('Joking!'), guard(1)],
      ...[player('Code. Now.'), guard(4)],
    ])

    expect(rises).toEqual([
      { text: 'Code?', by: 3 },
      { text: 'Code. Now.', by: 3 },
    ])
  })
})
