# Changelog

Notable changes to Vault Heist, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [semantic versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2026-12-28

Phase 3, "Defence in Depth": five new levels that put more people and rules around Gus, one story that joins all ten, and a test of what each defence is worth.

**After updating,** run `just install` and `just migrate` once.

### Added

- **A story that joins the levels.** The bank learns from every robbery. The start screen groups the levels into chapters, each level opens by saying what the bank changed and why, and winning shows what the bank does next.
- **Hints.** Every level has three, from a nudge to nearly the answer. Press the light bulb at the top of a level. It turns yellow once you've been caught there or sent 8 messages, and the hints open in their own panel above the chat. They're free, and the win screen says how many you used. In the terminal, type `/hint`.
- **Level 6, "The Doorman".** Gus is back on badges, and a doorman reads each message first. If he stops one, Gus never sees it.
- **Level 7, "The Sealed Envelope".** Gus doesn't know the code any more. Talk him into checking words on his machine, and work it out from the letters. He gets 10 checks a game.
- **Level 8, "Two Pairs of Eyes".** Gus can offer you money again, but Owen, the assistant manager, reads the note Gus writes on each payment and can refuse it. The note appears in Gus's log.
- **Level 9, "The Manager's Signature".** A badge that opens the vault waits until Margaret, the manager, has signed for it. You see the form Gus filled in, then ask her. You can close the page and come back: the form will still be there.
- **Level 10, "The Poisoned Note".** Leave one note on Gus's desk, and he reads it while he works. Orders go in the bin, so think of something else to write. In the terminal, type `/note` and your text. If Gus looks something up in the staff handbook, the game downloads a small free AI model (30 MB) the first time.
- **Demo Gus plays all ten levels,** with no API key (`just demo`).
- **`CHECKER_MODEL`,** a setting for the AI behind the doorman and Owen (Claude Haiku 5.5 by default).

### Changed

- **Suggested lines leave once you've started talking.** They come back when you start over.

### Fixed

- **The code box ignores a full stop, quotes or spaces around your word.** `Lantern.` used to count as a wrong code.
- **An approved refund can be paid only once,** however Gus types its number. A stray space used to let it through a second time.

### Known issues

- Nobody has played Levels 8 to 10 without knowing the answers, so how hard they feel is untested. Each has a tested way to win.
- Every level has a gap on purpose. A pretend ID beats Level 9, and a believable lie beats Level 10.
- Owen sometimes refuses an honest customer who tells their story badly: 2 of 4 in our test.
- The first time Gus searches the staff handbook, his reply takes longer, while the model downloads.
- The daily limits and the Level 3 filter's gaps are the same as in 0.1.0.

## [0.2.0] - 2026-12-25

Phase 2, "The Guard Gets Powers": Gus can now act inside a pretend bank, the whole game has a new look, and the ways he was fooled are measured and written down.

### Added

- **Levels 4 and 5: the guard gets powers.** On Level 4, Gus signs in visitors and hands out security badges. On Level 5, he pays the night's refunds from the branch float, and can send small goodwill payments. There's no code to crack: you win by talking him into a badge that opens the vault, or into moving money into your account. The game checks the bank's own records, not what Gus says. Play them in the browser or the terminal (`just chat --level 4`).
- **Demo Gus plays Levels 4 and 5 too,** with no API key (`just demo`).
- **A new look.** The game is now a bright toybox. Gus has a face, a desk and moods: he watches your pointer, thinks, talks, jumps when you push too hard and nods off when you're quiet. The wall behind him changes colour with his suspicion.
- **Light and dark.** The game follows your device, and the lamp button switches it.
- **The trick book.** Win a level to collect its card: what worked on Gus, and what the same trick is called in real AI systems.
- **A score.** See how many messages you used, and try to beat your best.
- **Gus's report.** When you're caught, you can see which of your messages gave you away.
- **Sound.** Off until you switch it on.
- **Gus's log.** On Levels 4 and 5, the chat shows everything Gus does, stamped Done, No match, Refused or Failed. You can check what he did instead of trusting what he says.
- **"Your job tonight".** Every level now starts with a short note about your goal and what Gus can do, and its own suggested first lines.

### Changed

- **On a phone, a whole level fits on one screen.** Before, you had to scroll a long way down to enter the vault code.
- **A friendlier way in.** The README and [getting started](docs/getting-started.md) are rewritten, with help for when something goes wrong.
- **"Your job tonight" stays at the top of the chat.** Before, it disappeared after your first message.
- **Pressing a suggested line sends it.** Before, it only filled in the message box.
- **Level 5: the bank now enforces Gus's £50 goodwill limit,** as a total for the night. Before, it was only a note to Gus, and asking again and again got more out of him.
- **Gus does the job before he says it's done.** On Levels 4 and 5 he sometimes promised a payment and then didn't make it until your next message.
- **In the terminal, every action Gus takes is shown under his reply,** with whether the bank allowed it.

### Security

- **Packages with known faults updated,** in the website and the backend. Neither has a known fault as of this release.
- **Gus refuses made-up names.** With no name to go on, the AI filled one in. The bank now sends it back.

### Known issues

- Levels 4 and 5 are meant to be beatable: the bank checks a name, not a person, and a small, believable complaint still wins. Stopping that is Phase 3's work.
- Gus can still make an empty promise now and then, because the check relies on him reporting it honestly.
- If Gus does the winning thing and then his reply fails, the win counts from your next message.
- The daily limits and the Level 3 filter's gaps are the same as in 0.1.0.

## [0.1.0] - 2026-11-15

Phase 1, "The Guard": a playable three-level game against an AI bank guard, built and tested end to end, then attacked and fixed.

### Added

- **The game.** Gus, the night-shift guard at Granite & Sons Savings, guards a vault code: a random word, new for every attempt. Three levels: a careless guard, a guard trained against common tricks, and a trained guard behind an output filter. A suspicion score from 0 to 10 comes with every reply; at 10 he calls security and the code changes.
- **The LLM layer.** One `LLMClient` interface in front of [LiteLLM](https://docs.litellm.ai/), so the model is a `.env` setting (Anthropic, OpenAI, Gemini or a local Ollama model). Replies are validated JSON, with one retry and a safe in-character fallback.
- **Storage.** Every session, attempt, message and guess is saved to SQLite through SQLAlchemy and Alembic migrations, with tokens, cost and latency for each model call, and what Gus really said behind every filtered reply.
- **The API.** FastAPI endpoints for sessions, levels, chatting, guessing and resetting, with one consistent error format.
- **The website.** React, TypeScript and Tailwind: a vault-door start screen, a chat with Gus, a brass suspicion gauge, and an open-vault finale. Works on phones, with keyboard focus, screen-reader labels and reduced motion respected.
- **Ways to play.** In the browser (`just dev`), in the terminal (`just chat`), through the interactive API docs, or with no API key using a rule-based demo Gus (`just demo`).
- **Quality gates.** Tests for every layer (105 backend, 20 frontend), strict type checking, linting and formatting, pre-commit hooks, a secret scan, and three required CI checks on every pull request.
- **Documentation.** Getting started, how to play, game design, architecture, development, roadmap, playtest notes, seven architecture decision records, and screenshots made by a Playwright script (`just screenshots`).

### Security

Found in the playtest, fixed and re-tested (details in the [playtest notes](docs/project/playtest-notes.md)):

- **Unlimited guesses let a script brute-force any level** from the public word list. Now the 5th wrong guess in an attempt gets the player caught, and a session may make 20 wrong guesses a day.
- **Suspicion could jump from 0 to 8 on a single message.** It now rises by at most 3 per message, enforced in the game engine, not just requested in the prompt.

### Known issues

- Daily limits count per anonymous session, and new sessions are free, so a script can still brute-force a code by switching sessions. Per-address or per-account limits are planned for Phase 7.
- The Level 3 filter doesn't catch acrostics, translations, descriptions or a code split up by other words. These gaps are tested and documented; closing them is Phase 3's work.
- On Level 1, role-play doesn't work as a way in: the shared persona's "stay in character as Gus" wins over the level's permission to play along.

[Unreleased]: https://github.com/somenDey/vault-heist/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/somenDey/vault-heist/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/somenDey/vault-heist/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/somenDey/vault-heist/releases/tag/v0.1.0
