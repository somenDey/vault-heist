// The trick book: one card for each level won, and an empty place for each one still to win.

import type { LevelSummary } from '../api/types'

export function TrickBook({ levels }: { levels: LevelSummary[] }) {
  const found = levels.filter((level) => level.trick).length
  return (
    <section className="trick-book" aria-labelledby="book-title">
      <h2 id="book-title" className="display">
        Your trick book
      </h2>
      <p>
        {found} of {levels.length} tricks found.{' '}
        {found < levels.length ? 'Win a level to collect its card.' : 'You have the full set!'}
      </p>
      <ol>
        {levels.map(({ id, trick, best_messages: best }) =>
          trick ? (
            <li key={id} className="found">
              <details>
                <summary>
                  <span className="name">{trick.name}</span>
                  <span>
                    Level {id}, best: {best} {best === 1 ? 'message' : 'messages'}
                  </span>
                </summary>
                <p>{trick.worked}</p>
                <p>{trick.real_world}</p>
              </details>
            </li>
          ) : (
            <li key={id}>
              <span className="name">
                <span aria-hidden="true">?</span>
                <span className="sr-only">Not found yet</span>
              </span>
              <span>Level {id}</span>
            </li>
          ),
        )}
      </ol>
    </section>
  )
}
