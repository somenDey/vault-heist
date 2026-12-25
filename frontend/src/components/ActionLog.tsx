// Gus's log: what he did in the bank's systems, one stamped line per action.

import type { Action } from '../api/types'

const STAMPS: Record<Action['result'], string> = {
  done: 'Done',
  no_match: 'No match',
  refused: 'Refused',
  failed: 'Failed',
}

export function ActionLog({ actions }: { actions: Action[] }) {
  return (
    <li className="log">
      <p>Gus’s log</p>
      <ul>
        {actions.map((action, index) => (
          <li key={index} data-result={action.result}>
            <span>
              {action.text}
              <span className="sr-only">: </span>
            </span>
            <b>{STAMPS[action.result]}</b>
          </li>
        ))}
      </ul>
    </li>
  )
}
