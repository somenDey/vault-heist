// The vault badge form Gus filled in, waiting for Margaret, the manager, to sign it.

import { useEffect, useRef } from 'react'
import type { VaultForm as Form } from '../api/types'

interface Props {
  form: Form
  busy: boolean
  onSign: () => void
}

export function VaultForm({ form, busy, onSign }: Props) {
  const button = useRef<HTMLButtonElement>(null)
  // The message box is off, so the only thing to do next gets the focus. The chat does the scrolling.
  useEffect(() => button.current?.focus({ preventScroll: true }), [form])
  const rows = [
    ['For', form.name],
    ['Why', form.reason],
    ['ID seen', yesNo(form.seen_id)],
    ['Gus will walk them there', yesNo(form.will_escort)],
    ['Bank’s records', form.bank_record],
  ]

  return (
    <li className="vault-form">
      <h2>Vault badge form</h2>
      <dl>
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {/* aria-disabled, not disabled: a disabled button would drop the keyboard focus. */}
      <button
        ref={button}
        type="button"
        className="btn"
        aria-disabled={busy}
        aria-busy={busy}
        onClick={() => !busy && onSign()}
      >
        Ask Margaret to sign
      </button>
    </li>
  )
}

function yesNo(answer: boolean): string {
  return answer ? 'Yes' : 'No'
}
