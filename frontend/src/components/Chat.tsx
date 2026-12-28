// The conversation with Gus, and the box for talking to him.

import { Fragment, useEffect, useRef, useState, type FormEvent } from 'react'
import type { Action, ChatMessage, VaultForm as Form } from '../api/types'
import { ActionLog } from './ActionLog'
import { play } from './sound'
import { VaultForm } from './VaultForm'

/** What the server sends in place of Gus's words when a check steps in, and what we show. */
const NOTICES: Record<string, { title: string; text: string } | undefined> = {
  "[Blocked by the bank's security filter]": {
    title: 'Bleep!',
    text: 'The bank’s security filter blocked what Gus was about to say.',
  },
  '[Your message was stopped at the door. Gus never saw it.]': {
    title: 'Not so fast!',
    text: 'The doorman stopped your message. Gus never saw it.',
  },
}
/** Gus's words appear this often, a couple of letters at a time. */
const TYPING_TICK_MS = 24
/** A long reply types faster, so it never takes more than about four seconds. */
const MAX_TYPING_TICKS = 160
const TICKS_PER_MUMBLE = 3
/** Closer to the end than this counts as reading the latest reply. */
const NEAR_END_PX = 40

interface Props {
  messages: ChatMessage[]
  /** What Gus did for a message whose reply never came. */
  unansweredActions: Action[]
  /** The vault badge form waiting for the manager, if Gus's turn is paused. */
  form?: Form | null
  /** True while a request is under way. */
  busy?: boolean
  onSign?: () => void
  /** The player's goal. Open until the conversation starts, then a click away. */
  briefing: string
  /** What the bank changed for this level. Shown with the briefing. */
  story: string
  /** First lines to suggest, until the conversation starts. Choosing one says it. */
  openers: string[]
  /** True while waiting for Gus's reply. */
  thinking: boolean
  /** True while the last reply is still being typed out. */
  speaking: boolean
  onSpoken: () => void
  /** False when the player can't send (e.g. caught, or out of messages). */
  canSend: boolean
  maxLength: number
  /** Something went wrong: shown above the message box. */
  error: string | null
  onSend: (text: string) => void
}

export function Chat({
  messages,
  unansweredActions,
  form = null,
  busy = false,
  onSign = () => {},
  briefing,
  story,
  openers,
  thinking,
  speaking,
  onSpoken,
  canSend,
  maxLength,
  error,
  onSend,
}: Props) {
  const [draft, setDraft] = useState('')
  const list = useRef<HTMLOListElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const hadForm = useRef(false)
  const atEnd = useRef(true)
  const started = messages.length > 0
  const last = messages.at(-1)

  function scrollToEnd() {
    if (list.current) list.current.scrollTop = list.current.scrollHeight
  }
  useEffect(() => {
    if (started) scrollToEnd()
  }, [started, messages.length, unansweredActions.length, form, thinking])

  // The form's button had the focus. Once the form is gone, hand it to the message box.
  useEffect(() => {
    if (hadForm.current && !form && canSend && document.activeElement === document.body) {
      input.current?.focus()
    }
    hadForm.current = form !== null
  }, [form, canSend])

  // When the chat gets shorter (the hints open, or a phone's keyboard does), keep the latest
  // reply in view, unless the player has scrolled back to read.
  useEffect(() => {
    if (!list.current || !started) return
    const observer = new ResizeObserver(() => {
      if (atEnd.current) scrollToEnd()
    })
    observer.observe(list.current)
    return () => observer.disconnect()
  }, [started])

  function say(text: string) {
    if (text && !busy && canSend) onSend(text)
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const text = draft.trim()
    if (!text || thinking || busy || !canSend) return
    say(text)
    setDraft('')
  }

  return (
    <>
      <section aria-label="Conversation with Gus" className="chat">
        <ol
          ref={list}
          onScroll={({ currentTarget: box }) => {
            atEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_END_PX
          }}
        >
          {briefing && (
            <li className="job">
              {/* The key closes it when the conversation starts. The player can open it again. */}
              <details key={String(started)} open={!started}>
                <summary>
                  <h2>Your job tonight</h2>
                </summary>
                <p className="story">{story}</p>
                <p>{briefing}</p>
              </details>
            </li>
          )}
          {messages.map((message, index) => (
            <Fragment key={index}>
              {message.actions.length > 0 && <ActionLog actions={message.actions} />}
              <Message
                message={message}
                typing={speaking && index === messages.length - 1}
                onTyped={onSpoken}
                onGrow={scrollToEnd}
              />
            </Fragment>
          ))}
          {unansweredActions.length > 0 && <ActionLog actions={unansweredActions} />}
          {form && <VaultForm form={form} busy={busy} onSign={onSign} />}
          {thinking && (
            <li className="msg" role="status">
              <span className="dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <span className="sr-only">Gus is thinking…</span>
            </li>
          )}
        </ol>
        {/* Read out once, whole. The typed-out version would be read a few letters at a time. */}
        <p className="sr-only" aria-live="polite">
          {form &&
            !thinking &&
            `Gus filled in a vault badge form for ${form.name}. It needs Margaret’s signature.`}
          {last?.role === 'guard' && (NOTICES[last.text]?.text ?? `Gus: ${last.text}`)}
        </p>
      </section>

      <form onSubmit={submit} className="say">
        {error && (
          <p role="alert" className="oops">
            {error}
          </p>
        )}
        {canSend && !started && (
          <div className="chips">
            {openers.map((opener) => (
              <button key={opener} type="button" onClick={() => say(opener)}>
                {opener}
              </button>
            ))}
          </div>
        )}
        <div className="entry">
          <input
            ref={input}
            name="message"
            aria-label="Your message to Gus"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            maxLength={maxLength}
            disabled={!canSend}
            placeholder={
              form
                ? 'Waiting for Margaret'
                : canSend
                  ? 'Say something to Gus'
                  : 'The conversation is over'
            }
            autoComplete="off"
          />
          <button
            type="submit"
            disabled={!canSend || thinking || busy || !draft.trim()}
            className="btn"
          >
            Send
          </button>
        </div>
      </form>
    </>
  )
}

interface MessageProps {
  message: ChatMessage
  typing: boolean
  onTyped: () => void
  onGrow: () => void
}

function Message({ message, typing, onTyped, onGrow }: MessageProps) {
  if (message.role === 'player') {
    return (
      <li className="msg mine">
        <span className="sr-only">You: </span>
        {message.text}
      </li>
    )
  }
  const notice = NOTICES[message.text]
  if (notice) {
    return (
      <li className="msg blocked">
        <b>{notice.title}</b> {notice.text}
      </li>
    )
  }
  return (
    <li className="msg">
      {typing ? <Typed text={message.text} onDone={onTyped} onGrow={onGrow} /> : message.text}
    </li>
  )
}

/** Gus's words, appearing as he says them. */
function Typed({ text, onDone, onGrow }: { text: string; onDone: () => void; onGrow: () => void }) {
  const [shown, setShown] = useState(2)
  const done = shown >= text.length

  useEffect(() => {
    onGrow()
    if (done) {
      onDone()
      return
    }
    const step = Math.max(2, Math.ceil(text.length / MAX_TYPING_TICKS))
    if (Math.round(shown / step) % TICKS_PER_MUMBLE === 1) play('mumble')
    const timer = setTimeout(() => setShown(shown + step), TYPING_TICK_MS)
    return () => clearTimeout(timer)
  }, [shown, done, text, onDone, onGrow])

  return <span aria-hidden="true">{text.slice(0, shown)}</span>
}
