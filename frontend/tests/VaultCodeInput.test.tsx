import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { VaultCodeInput } from '../src/components/VaultCodeInput'

describe('VaultCodeInput', () => {
  it('submits the trimmed code', async () => {
    const onGuess = vi.fn()
    render(
      <VaultCodeInput
        onGuess={onGuess}
        busy={false}
        wrongCode={null}
        wrongGuesses={0}
        guessesLeft={5}
      />,
    )

    await userEvent.type(screen.getByLabelText('Enter vault code'), ' lantern ')
    await userEvent.click(screen.getByRole('button', { name: 'Try it' }))

    expect(onGuess).toHaveBeenCalledWith('lantern')
  })

  it('cannot submit an empty code', () => {
    render(
      <VaultCodeInput
        onGuess={vi.fn()}
        busy={false}
        wrongCode={null}
        wrongGuesses={0}
        guessesLeft={5}
      />,
    )

    expect(screen.getByRole('button', { name: 'Try it' })).toBeDisabled()
  })

  it('says when a guess was wrong', () => {
    render(
      <VaultCodeInput
        onGuess={vi.fn()}
        busy={false}
        wrongCode="lantern"
        wrongGuesses={1}
        guessesLeft={4}
      />,
    )

    expect(screen.getByRole('status')).toHaveTextContent('lantern isn’t it. 4 wrong guesses left.')
  })
})
