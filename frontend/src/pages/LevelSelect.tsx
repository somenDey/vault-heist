// The home page: what the game is, the levels, and the player's trick book.

import { useEffect, useState, type CSSProperties } from 'react'
import { Link } from 'react-router'
import { ApiError, type Api } from '../api/client'
import type { Chapter, LevelSummary } from '../api/types'
import { GusAtDesk } from '../components/GusAtDesk'
import { SoundButton, ThemeButton } from '../components/Icons'
import { LevelCard } from '../components/LevelCard'
import { TrickBook } from '../components/TrickBook'

const REPO_URL = 'https://github.com/somenDey/vault-heist'
/** How far each letter of the title leans, in degrees. */
const LETTER_LEAN = [-4, 3, -2, 4, -3]

export function LevelSelect({ api }: { api: Pick<Api, 'listLevels'> }) {
  const [levels, setLevels] = useState<LevelSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [opening, setOpening] = useState<number | null>(null)

  useEffect(() => {
    api
      .listLevels()
      .then(setLevels)
      .catch((err: unknown) =>
        setError(err instanceof ApiError ? err.message : 'Could not load the levels.'),
      )
  }, [api])

  // The call to action points at the first level the player hasn't cracked yet.
  const next = levels?.find((level) => !level.cleared) ?? levels?.[0]
  const started = levels?.some((level) => level.cleared) ?? false

  return (
    <main className={`home ${opening === null ? '' : 'card-opening'}`}>
      <div className="hero">
        <div className="rays" />
        <div className="top">
          <span>Granite &amp; Sons Savings</span>
          <SoundButton />
          <ThemeButton />
        </div>
        <div className="intro">
          <div className="words">
            <h1 className="title display" translate="no">
              <span className="sr-only">Vault Heist</span>
              <TitleWord letters="Vault" delay={0} />
              <TitleWord letters="Heist" delay={5} />
            </h1>
            <p className="lead">
              Gus guards the vault. Talk him out of the code before he calls security.
            </p>
            {/* Always takes up its space, so the page doesn't jump when the levels arrive. */}
            <div className="start">
              {next && (
                <Link to={`/levels/${next.id}`} viewTransition className="btn btn-pop">
                  {started ? `Continue with level ${next.id}` : 'Start level 1'}
                </Link>
              )}
            </div>
          </div>
          <div className="art">
            <GusAtDesk mood={1} />
          </div>
        </div>
        <div className="desk-edge" />
      </div>

      <section className="levels" aria-labelledby="levels-title">
        <h2 id="levels-title" className="display">
          Pick a level
        </h2>
        <p className="story">
          Every time you rob the bank, the bank learns from it. So each level is there because of
          the one before.
        </p>
        {error && (
          <p role="alert" className="oops">
            {error}
          </p>
        )}
        {!levels && !error && (
          <div className="tiles loading" role="status" aria-label="Loading levels">
            {[0, 1, 2, 3, 4].map((tile) => (
              <div key={tile} className="tile waiting" />
            ))}
          </div>
        )}
        {levels && (
          <div className="chapters">
            {byChapter(levels).map(({ chapter, levels: inChapter }) => (
              <section
                key={chapter.id}
                className="chapter"
                aria-labelledby={`chapter-${chapter.id}`}
                style={{ '--levels': inChapter.length } as CSSProperties}
              >
                <h3 id={`chapter-${chapter.id}`}>
                  Chapter {chapter.id}: {chapter.name}
                </h3>
                <p>{chapter.description}</p>
                <ol className="tiles">
                  {inChapter.map((level) => (
                    <LevelCard
                      key={level.id}
                      level={level}
                      opening={opening === level.id}
                      onOpen={() => setOpening(level.id)}
                    />
                  ))}
                </ol>
              </section>
            ))}
          </div>
        )}
      </section>

      {levels && <TrickBook levels={levels} />}

      <footer>
        A portfolio project about prompt injection. <a href={REPO_URL}>Source on GitHub</a>
      </footer>
    </main>
  )
}

/** The levels grouped by chapter, both in the order the server sent them. */
function byChapter(levels: LevelSummary[]) {
  const chapters = new Map<number, { chapter: Chapter; levels: LevelSummary[] }>()
  for (const level of levels) {
    const group = chapters.get(level.chapter.id) ?? { chapter: level.chapter, levels: [] }
    group.levels.push(level)
    chapters.set(level.chapter.id, group)
  }
  return [...chapters.values()]
}

/** One word of the title. Its letters drop in one after another, and bounce when touched. */
function TitleWord({ letters, delay }: { letters: string; delay: number }) {
  return (
    <span className="word" aria-hidden="true">
      {[...letters].map((letter, i) => (
        <i
          key={i}
          style={{ rotate: `${LETTER_LEAN[i]}deg`, animationDelay: `${(i + delay) * 60}ms` }}
        >
          {letter}
        </i>
      ))}
    </span>
  )
}
