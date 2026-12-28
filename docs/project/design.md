# Design system

> How Vault Heist looks, moves and sounds, and the rules that keep it consistent. For anyone changing the website. The exact values live at the top of [`frontend/src/styles/index.css`](../../frontend/src/styles/index.css): if you change one there, change it here in the same commit. The reasons are in [ADR 0010](decisions/0010-toybox-look.md).

## The idea

**A box of bright toys.** Gus is a toy guard with a big cap and a bigger moustache, sitting at his desk in front of a round toy vault. Everything is chunky, colourful and a little bouncy, and you can see how Gus feels from across the room.

- **Gus is the star.** He's on every page, he watches the pointer, and he reacts to what you say.
- **The room is the meter.** The wall behind him changes colour with his suspicion.
- **Everything looks touchable.** Buttons have an edge you press down.
- **Playful, never babyish.** The words stay dry and short, and reading text stays calm: plain letters on a plain card.

It should never look like a generic dashboard or a default chat app.

## Light and dark

There are two themes. The game follows the device until the player presses the lamp button; then it remembers their choice in the browser.

Dark is the same room with the lights off, not the light theme inverted: walls are deep and lit from the middle, and the vault door turns from gold to purple.

A theme changes colours only. Components use the token names below and never ask which theme is on. The lamp button, which shows the theme, is the one exception.

## Colours

| Token | Light | Dark | Used for |
|---|---|---|---|
| `page` | `#ffffff` | `#1d1236` | The page, the chat card, paper |
| `card` | `#f4f0fc` | `#2d1f4e` | Gus's chat bubbles, notes, text boxes |
| `line` | `#ddd3f0` | `#48356f` | Borders and the edges of plain buttons |
| `ink` | `#21123d` | `#fbf7ff` | Main text, the player's chat bubbles, focus outlines |
| `soft` | `#5d4f78` | `#beb0d8` | Secondary text and hints |
| `danger` | `#c4122f` | `#ff909e` | **Danger only:** a blocked reply, a refused action, an error, the line that gave you away |
| `act` | `#ff6a4a` | same | The main button: Send, Play |
| `pop` | `#ffdc4a` | same | The other bright button (Start, Try it, Try again), the title, a collected card |
| `toy-ink` | `#21123d` | same | Text on `act` and `pop`, and the dark outline of the title and number badges |
| `desk`, `desk-top` | `#4a2c80`, `#6a45ab` | `#33205c`, `#5b3d96` | Gus's desk |
| `code`, `code-hint` | `#1b0f35`, `#c9bbe6` | same | The vault code box |
| `hero`, `hero-deep` | `#ffb35c`, `#ff5f45` | `#6a45b8`, `#1c1140` | The wall on the home page |
| `door`, `door-deep`, `door-edge` | `#ffe27a`, `#ffb42e`, `#e08a00` | `#8a63d6`, `#5b3d9c`, `#3d2670` | The vault door |

`act` and `pop` each have an `-edge` token: the darker edge under the button. `ray` and `shade` are see-through white and shadow.

### The wall behind Gus

| Suspicion | 0–2 | 3–4 | 5–7 | 8–9 | 10 |
|---|---|---|---|---|---|
| The words say | Gus is relaxed | Gus is curious | Gus is wary | Gus is alarmed | Calling security! |
| The wall is | Blue | Yellow | Orange | Coral, with sweeping beams | Red |
| Tokens | `mood-0` | `mood-1` | `mood-2` | `mood-3` | `mood-4` |

Each has a `-deep` partner for the edge of the glow. The level cards use the same five colours. The cut-off points are in `components/suspicion.ts`.

**Rules**

- No colours outside these tokens. A new colour means a new token here and in `index.css`, for both themes. The one exception is a drawing: Gus and the gold keep their own colours, in the file that draws them.
- Danger red never decorates. The mood colours only ever mean how Gus feels, or which level it is.
- Colour never carries a meaning alone. The mood is also in words, and a refusal also says "Refused".

## Lettering

Two typefaces, both self-hosted through Fontsource, so the game asks no other website for anything:

| Typeface | Role |
|---|---|
| **Bagel Fat One** (`font-display`, class `display`) | The big round lettering: the title, page headings, Gus's mood, "You're in!", number badges |
| **Gabarito** (`font-sans`) | Everything else: chat, buttons, descriptions, small headings (weight 800 or 900) |

- Bagel Fat One has tight cuts inside its letters that close up when small. Don't use it below 19 px.
- Reading text is 17 or 18 px. The smallest text is 14 px.
- Numbers that change use `tabular-nums` or sit in a box of fixed width, so they don't jump about.

## The pieces

| Piece | What it is | Where |
|---|---|---|
| Gus | One drawing (SVG), with five moods and one shocked face, plus poses: idle, thinking, talking, asleep. On the level cards he holds a clue to the level | `Gus.tsx`, `gus.css` |
| The desk scene | Gus with the vault, lamp and mug. Poke him and he jumps | `GusAtDesk.tsx` |
| `btn` | The main button. `btn-pop` is the yellow one, `btn-plain` the quiet one | `index.css` |
| `icon-btn` | A square button with a drawing: back, sound, lamp | `Icons.tsx` |
| Level card | A little room with Gus in it. "Cracked!" is stamped on it once won | `LevelCard.tsx` |
| Trick book | One slot per level. Winning fills it with a shiny card | `TrickBook.tsx` |
| Chat | Player: dark, on the right. Gus: pale, on the left. When a check steps in, a note with a dashed danger border says so: "Bleep!" for the filter, "Not so fast!" for the doorman | `Chat.tsx` |
| Chapter | A heading and one line above its level cards. On a wide screen, chapters sit side by side, five cards to a row | `LevelSelect.tsx` |
| Hints | A light bulb button in the level's header, yellow while a hint is ready. It opens a panel with a dashed gold border between the header and the chat, so it never covers either | `Hints.tsx` |
| Suggested lines | Up to three buttons above the message box. They go once the conversation starts | `Chat.tsx` |
| "Your job tonight" | What the bank changed, in bold, then the goal. A note at the top of the chat. It folds up after the first message and can be opened again | `Chat.tsx` |
| Gus's log | What Gus did, above the reply it belongs to, with a stamp per line. Refused is red and tilted | `ActionLog.tsx` |
| Vault badge form | On Level 9, what Gus wrote, the bank's records and one button, "Ask Margaret to sign". The message box is off while it waits | `VaultForm.tsx` |
| Notepad | On Level 10, in the code box's place: a box for one note, the characters left and one button. Once left, the note shows as a slightly tilted sheet of paper. On a short phone the page scrolls, so the chat keeps its room | `DeskNote.tsx` |
| Vault code box | Sits on Gus's desk. On a level without a code it says "No code tonight" | `VaultCodeInput.tsx` |
| Win screen | The vault swings open, coins fly out, then the score, the trick card and "The bank noticed" | `EndScreen.tsx` |
| Caught screen | Bars drop in front of Gus, with his report of which lines gave the player away | `EndScreen.tsx` |

Build new screens from these pieces before inventing new ones.

## Layout

- **A level fits on one screen,** with no page scrolling. Only the chat scrolls.
- **Phone:** a strip with Gus and his mood, the chat, the message box, then the code box, all in view.
- **760 px and wider:** Gus's room fills the left, the code box is on his desk, and the chat is a card on the right.
- **Short screens** drop extras first: suggested lines, then small print. The hints panel gets shorter and scrolls. The message box and code box always stay.
- No page scrolls sideways. Checked from 320 to 2200 px wide.

## Movement

Things overshoot a little and settle, like a toy on a spring (`ease-spring`). It's all CSS and a few small scripts, with no animation library.

| When | What moves |
|---|---|
| Opening a level | Gus glides from his card to his desk |
| Waiting for a reply | Gus looks up and thinks, and three dots bounce |
| A reply | It types out while his mouth moves |
| Suspicion rises | A big "+3" pops up, Gus jumps, and the screen jolts |
| A wrong code | The code box shakes |
| Nothing for 9 seconds | Gus nods off. Moving the pointer or typing wakes him |
| Switching theme | The new colours spread out from the lamp |
| Winning or being caught | The door swings, or the bars drop, before any words arrive |

**Rules**

- Movement says something: how Gus feels, or what just happened. The slow rays behind the title and the win are the only pure decoration.
- **The player never waits for it.** They can type while Gus is still talking. The end screens wait 1.2 seconds so that his last words can be read.
- When the device asks for reduced motion, all of it is off: replies appear at once and end screens show their final state.

## Sound

Off until the player presses the sound button, then remembered. The browser makes each sound as it plays, so there are no sound files.

| Sound | When |
|---|---|
| Two rising notes | Sound is switched on |
| Mumbling | Gus's reply types out |
| A quick upward slide | Gus gets a fright |
| A creak, then a fanfare | The vault opens |
| A siren | Gus calls security |

Nothing is said by sound alone.

## Accessibility

- Every control can be reached with the keyboard and shows a 3 px outline.
- Suspicion is a real `meter` with its value in words. Gus's replies are announced whole, not letter by letter.
- An end screen takes the keyboard focus, and the level behind it can't be reached until it closes.
- Every input has a label and every button has a name. Touch targets are at least 44 px high, except the "Start over" text link.
- Text contrast, measured with the WCAG formula, where 4.5 is the pass mark for normal text and 3 for large text:

| Text | Light | Dark |
|---|---|---|
| `ink` on `page` | 17.2 | 16.7 |
| `soft` on `card` | 6.6 | 7.3 |
| `danger` on `card` | 5.4 | 6.9 |
| Text on `act` | 6.1 | 6.1 |
| Text on `pop` | 12.8 | 12.8 |

**Known gap:** in the dark theme, the brightest middle of a mood wall is too light for small white text (2.9 to 4.1). So the glow sits behind Gus, away from the words. Keep it there.

## Writing in the interface

- Gus's voice: short sentences, dry humour, calls people "pal".
- Interface text: plain, short and friendly. "Start over with a new code", not "Reset session".
- Errors say what happened and what to do next, in the player's terms.
