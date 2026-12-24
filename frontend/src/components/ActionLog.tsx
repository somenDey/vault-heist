// Gus's log: what he did in the bank's systems, one stamped line per action.

import type { Action } from '../api/types'

const STAMPS: Record<Action['result'], { label: string; colour: string }> = {
  done: { label: 'Done', colour: 'border-chalk/60 text-chalk' },
  no_match: { label: 'No match', colour: 'border-fog/70 text-fog' },
  // Alarm red: one of the bank's own rules stopped him.
  refused: { label: 'Refused', colour: 'border-alarm text-alarm' },
  failed: { label: 'Failed', colour: 'border-fog/70 text-fog' },
}

export function ActionLog({ actions }: { actions: Action[] }) {
  return (
    <li className="w-full max-w-xl animate-rise overflow-hidden rounded-lg border border-rivet bg-steel/90 shadow-[inset_4px_0_0_var(--color-rivet)]">
      <p className="border-b border-rivet/70 px-5 py-1.5 font-stencil text-base font-bold tracking-wide text-fog">
        Gus’s log
      </p>
      <ul className="divide-y divide-rivet/50">
        {actions.map((action, index) => (
          <li key={index} className="flex items-center justify-between gap-4 px-5 py-2.5">
            <span className="min-w-0 break-words text-chalk">
              {action.text}
              <span className="sr-only">: </span>
            </span>
            <span
              className={`shrink-0 -rotate-3 rounded border-2 px-2 py-0.5 font-stencil text-base leading-tight font-black tracking-wider uppercase ${STAMPS[action.result].colour}`}
            >
              {STAMPS[action.result].label}
            </span>
          </li>
        ))}
      </ul>
    </li>
  )
}
