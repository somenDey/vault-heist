import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import { SoundButton, ThemeButton } from '../src/components/Icons'

afterEach(() => {
  delete document.documentElement.dataset.theme
})

describe('theme and sound buttons', () => {
  it('switches the theme and remembers the choice', async () => {
    render(<ThemeButton />)

    await userEvent.click(screen.getByRole('button', { name: /Turn the lights off/ }))

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('vault-heist.theme')).toBe('dark')
    expect(screen.getByRole('button', { name: /Turn the lights on/ })).toBeInTheDocument()
  })

  it('keeps sound off until the player asks for it', async () => {
    render(<SoundButton />)
    const button = screen.getByRole('button', { name: 'Sound' })
    expect(button).toHaveAttribute('aria-pressed', 'false')

    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-pressed', 'true')

    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-pressed', 'false')
  })
})
