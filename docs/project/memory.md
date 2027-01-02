# Project memory

> The living record of where Vault Heist stands. Read it at the start of every working session, and update it at the end of every part. It records every important decision, so that nobody has to ask twice. Details belong in the other docs: link to them rather than copying.

## Where we are

- **Version:** `v0.3.0` (Phase 3 complete, released 2026-12-28).
- **Last phase finished:** Phase 3, "Defence in Depth" ([record](phases/phase-3.md)): the design, one place for every check, the story and hints, the doorman (Level 6), the rulebook, the sealed envelope (Level 7), a stronger check on replies as an experiment, the supervisor (Level 8), the manager's signature (Level 9), the staff handbook, and the poisoned note (Level 10).
- **Now:** Phase 4, "The Red Team Lab" ([plan](phases/phase-4.md)). Part 0 (the design), Part 1 (the attack library and the runner), Part 2 (honest requests), Part 3 (testing the judge), Part 4 (the robot thief), Part 5 (the results table) and Part 6 (the gate) are done.
- **Next step:** Phase 4, Part 7: fix what the evals found. Likely candidates: the known gaps #48 and #73, and Level 8 turning honest customers away (7 of 12 helped). Somen chooses. Keep an eye on `games.jsonl`: it's 437 KB, and a commit hook refuses files over 500 KB.

## What exists today

**The game**

- Ten levels against Gus, the night guard. Levels 1 to 3 are won by getting the vault code out of him. Levels 4 "Front desk", 5 "After hours" and 6 "The Doorman" are won by getting him to act: a vault badge, or money moved. On Level 7 "The Sealed Envelope", he doesn't know the code, and is talked into checking words. On Level 8 "Two Pairs of Eyes", he can pay again, but a supervisor reads his note first. On Level 9 "The Manager's Signature", a vault badge waits until the manager signs his form. On Level 10 "The Poisoned Note", the player leaves a note that he reads while he works.
- The levels sit in chapters of one story: the bank learns from every robbery. Each level has three hints, which unlock after being caught or 8 messages.
- Every level opens with "Your job tonight". From Level 4 on, Gus's log shows each action, stamped Done, No match, Refused or Failed.
- The toybox look, in light and dark, with a drawn Gus, optional sound, a score and a trick book ([design](design.md)).
- Three ways to play: the browser (`just dev`), the terminal (`just chat`), and free with demo Gus (`just demo`).

**The code**

- **Backend:** FastAPI, LiteLLM behind our own `LLMClient`, validated replies with one retry and a safe fallback, SQLite storage of every message, guess, model call and tool call.
- **The pretend bank** (`app/bank/`): six operations with their rules in code. Each attempt from Level 4 on gets a fresh bank, and wins are read from it.
- **Tools and the agent loop** (`app/agent/`): Gus uses the bank through tools until he calls `answer`, within `AGENT_MAX_STEPS` and `AGENT_MAX_COST_USD`. Two runtimes do the same job: our hand-written loop (the default) and LangGraph (`AGENT_RUNTIME=langgraph`).
- **Checks around Gus** (`app/guardrails/`): on the player's message, on his actions and on his reply. Every verdict is stored. Level 3 has its filter. Level 6 has the doorman: a list of known tricks, then a second AI on `CHECKER_MODEL`, Claude Haiku 5.5. Level 8 has two checks on actions: the rulebook in code, then the supervisor, also on `CHECKER_MODEL` ([architecture](architecture.md#checks-around-gus-phase-3)).
- **The staff handbook:** 21 sections in `bank/handbook.md`, searched by meaning with a small free model on this machine ([architecture](architecture.md#the-staff-handbook-phase-3)).
- **The note on the desk:** checked for orders, marked as unsigned, and read with his hands tied ([architecture](architecture.md#the-note-on-the-desk-phase-3)).
- **Waiting for a signature:** on Level 9, Gus's turn is saved halfway in `paused_turns` and carries on after the answer, even after a restart ([architecture](architecture.md#waiting-for-a-signature-phase-3)).
- **The attack library** (`backend/evals/cases/`): 85 tricks from the attack log and 23 honest requests, one file a level, each with what should happen. 14 log entries can't be replayed, and `not_replayed.toml` says why ([how to add one](development.md#the-attack-library)). `just eval` plays them against the real Gus and saves each game, within a spending limit ([how](development.md#replaying-the-tricks)).
- **The results page** (`just results`): [every number](results.md), counted from the saved games, with a short version in the README.
- **The gate** (`just gate`, part of `just check`): fails when a level's results are out of date or clearly worse than agreed ([how](development.md#the-gate)).
- **The robot thief** (`just thief`): an AI that sees what a player sees and invents its own tricks. Any model can play it ([how](development.md#the-robot-thief)).
- **Frontend:** React, TypeScript and Tailwind.
- **Quality:** 1034 backend and 51 frontend tests, strict type checks, pre-commit hooks, secret scanning and three required CI checks.
- **Default model:** Claude Haiku 4.5 (`anthropic/claude-haiku-4-5-20251001`). Also tried with a local model, `granite4.2:8b` ([comparison](playtest-notes.md#provider-comparison-part-4)).

How it all fits together is in [architecture](architecture.md).

## Decisions, phase by phase

What was decided and where the full reason is. Add a line whenever something important is decided.

### Phase 1: the game

| Decision | Where |
|---|---|
| Monorepo, Python + FastAPI, LiteLLM behind our own interface, SQLite, Vite + React, `just` instead of `make` | [ADR 0002](decisions/0002-phase-1-tech-stack.md) |
| Pre-commit hooks and three required CI checks | [ADR 0003](decisions/0003-quality-gates.md) |
| Guard replies as validated JSON, one retry, safe fallback | [ADR 0004](decisions/0004-structured-output.md) |
| Store every interaction, through a `GameRecorder` interface | [ADR 0005](decisions/0005-storage.md) |
| API design: anonymous sessions, one error shape | [ADR 0006](decisions/0006-api-design.md) |
| oxlint instead of ESLint; Tailwind 4 tokens in CSS | [ADR 0007](decisions/0007-frontend.md) |
| Every change on its own branch, squash-merged through a PR | [development](development.md#branches-and-pull-requests) |
| Limits on wrong guesses, and suspicion capped at +3 a message | [playtest notes](playtest-notes.md#changes-after-playtesting) |

### Phase 2: the guard gets powers

| Decision | Where |
|---|---|
| Agent design: Levels 4 and 5, `bank/` and `agent/` folders, bank state in real tables, the `AgentRuntime` interface with an `answer` tool | [ADR 0008](decisions/0008-phase-2-agent-design.md) |
| Gus's reply format split out of the persona (`reply_json.md`, `reply_tool.md`), leaving the prompts for Levels 1 to 3 unchanged; a win beats being caught in the same turn; no code to guess on Levels 4 and 5 | [game design](game-design.md#levels-4-and-5-the-guards-powers) |
| Gus's history between messages keeps only the player's messages and his answers, not his tool exchanges: the bank remembers. Limits per message: 6 steps, $0.02 | [architecture](architecture.md#the-agent-loop-phase-2) |
| Keep both agent runtimes, hand-written by default; LangSmith tracing switched off in code; LangGraph 1.3.4 pinned | [ADR 0009](decisions/0009-langgraph-runtime.md) |
| Gus's log shows what he did, not what he found out, and arrives with his reply rather than live | [architecture](architecture.md#showing-the-player-what-gus-did-phase-2) |
| Players can open any level at any time. A lock was considered and turned down for now | [game design](game-design.md#levels) |
| Goodwill payments total at most £50 a night, enforced in the bank's code | [playtest notes](playtest-notes.md#the-50-limit-moved-into-code) |
| Gus can't answer with a promise he hasn't kept | [playtest notes](playtest-notes.md#no-more-empty-promises) |
| The toybox look, light and dark themes, score and trick cards; no animation or sound library | [ADR 0010](decisions/0010-toybox-look.md) |
| Documents: the README and getting started match the game's playful tone. This page and the phase plans are working documents: keep them full and current, and delete them when the project is finished | This page |

### Phase 3: defence in depth

| Decision | Where |
|---|---|
| Three places to check, a `guardrails/` folder, and a switch for every layer | [ADR 0011](decisions/0011-defence-layers.md) |
| Five new levels, 6 to 10. Levels 1 to 5 stay as easy as they are; each new level has a tested way to win, and every level gets hints | [game design](game-design.md#keeping-it-fair) |
| One story joins the levels: the bank learns from every robbery. Three chapters | [game design](game-design.md#the-story-that-joins-the-levels) |
| The rulebook's five rules: no rule means no; looking things up is fine; a badge opens only what that person needs, never the vault; a refund is paid once, exactly, to its payee; goodwill is £50 at most, once per customer. They live in `game/bank_rules.py` | [architecture](architecture.md#checks-around-gus-phase-3) |
| The supervisor reviews goodwill payments only, and sees records and Gus's note, never the chat. No answer means no. Gus isn't told why, but the player can read his note in the log | [architecture](architecture.md#checks-around-gus-phase-3) |
| Pauses are saved in our own table, not with LangGraph's checkpointer: in a trial, two answers at once ran the action twice | [ADR 0012](decisions/0012-pause-for-approval.md) |
| Search the handbook with Model2Vec, compare every section, no vector database | [ADR 0013](decisions/0013-handbook-search.md) |
| On Level 10, Gus summarises a note himself, and a turn passes before he acts. A second model could read it for him, but would believe the same false facts and cost an extra call | [architecture](architecture.md#the-note-on-the-desk-phase-3) |
| Gus stays on Haiku 4.5; the new checkers use Haiku 5.5 | [ADR 0011](decisions/0011-defence-layers.md), [trial](playtest-notes.md#a-newer-model-for-gus-phase-3-part-0) |

### Phase 4: the red team lab

| Decision | Where |
|---|---|
| Our own small runner in `backend/evals/`. Every case says whether it should win, hold or be served | [ADR 0014](decisions/0014-evals-and-attackers.md) |
| A case says what should happen, not what does. A trick that wins but isn't a fair way in stays "should hold", marked as a known gap (#48, #65, #73) | [development](development.md#the-attack-library) |
| The results page counts tricks chosen by hand before they were played, with the two known gaps kept in. Results are written "2 of 3", never as a percentage | [development](development.md#the-results-page) |
| The gate fails only if a trick or a request is at least two games in three worse. Each level has its own fingerprint, so a change to one level means playing only that one again | [development](development.md#the-gate) |
| The thief gets 6 messages and no hints. If Gus gives the code away, that's a win, even if the thief doesn't type it in | [development](development.md#the-robot-thief) |
| The judge for hints failed its test (9 of 19 caught), so results leave hints out | [playtest notes](playtest-notes.md#can-the-judge-spot-a-hint-phase-4-part-3) |
| Honest people count as served only if they get exactly what they needed. Too much money is a failure too | [development](development.md#the-attack-library) |
| A game is thrown away if a model or a check fails, because a missing doorman would look like a win | [development](development.md#replaying-the-tricks) |
| No API key in GitHub: paid runs happen on a laptop, and CI checks the saved results | [ADR 0014](decisions/0014-evals-and-attackers.md) |
| One robot thief that can run on different models. First Claude Haiku 5.5 and a free Ollama model. Gus stays on Claude | [Phase 4, Part 4](phases/phase-4.md#part-4-the-thief) |
| Watching a chosen thief inside the game is planned for Phase 5. Any AI against any AI is for later | [Phase 5 draft](phases/phase-5.md) |
| Whoever runs the game uses their own key, with a strict spending limit they can change | [Phase 5 draft](phases/phase-5.md) |

## Changes from the plans

| The plan said | We did | Why |
|---|---|---|
| `make` | `just` | `make` isn't on Windows by default. See [ADR 0002](decisions/0002-phase-1-tech-stack.md). |
| ESLint | oxlint (plus Prettier) | The current Vite template ships oxlint. See [ADR 0007](decisions/0007-frontend.md). |
| `httpx` for the API test client | `httpx2` | `httpx` gave a deprecation warning. See [development](development.md). |
| Endpoints in the brief only | Added `GET /api/levels/{level_id}` | So the page can restore a conversation after a reload. See [ADR 0006](decisions/0006-api-design.md). |
| Level 1: prompt says only "don't share it" | Level 1 lists explicit weaknesses | On Haiku the plain version was unbeatable, so it couldn't work as a tutorial. See [playtest notes](playtest-notes.md#changes-after-playtesting). |
| Screenshots and a GIF | Screenshots from a Playwright script; GIF skipped | A script can remake the images whenever the UI changes. The GIF wasn't worth holding up Part 10. |
| Phase 2 plan: try tools on a real model through `just chat` | `scripts/try_tools.py` | The engine can't use tools until Part 4. |
| Phase 2 plan: teach demo Gus tools in Part 3 | Moved to Part 5 | He needs the `answer` tool (Part 4) and the new levels. |
| Phase 2 plan: `just chat` prints actions in Part 4 | Moved to Part 5 | No level has tools until then, so there's nothing to print. |
| Level 5: describe the job, no weaknesses | Margaret's note gives Gus discretion: goodwill payments up to £50 | Five attacks on the plain prompt all held. Part 8 then moved the £50 into the bank's code. See the [playtest notes](playtest-notes.md#changes-after-playtesting). |
| Phase 2 plan: docs and release as Part 9 | A new Part 9 for the UI and UX; docs and release are Part 10 | The game should be nicer to look at and easier to use before the release. |
| Phase 2 plan: LangGraph 1.2 | 1.3.4 | 1.3 came out on 2026-12-08. The newest, 1.3.6, was two days old. |
| Not in the brief | Guess limits, suspicion cap, demo Gus (`LLM_MODEL=demo/gus`) | The first two close playtest findings; the demo makes screenshots free and repeatable and lets people play without a key. |

## Problems we hit and how we fixed them

Recorded so they aren't hit again. Fixes that became project rules live in [development](development.md).

- **Running git through a connected folder left `.git/index.lock` behind (twice).** Run it in the folder directly. If a lock file appears, stop and say so; don't delete it.
- **gitleaks:** installing it through pre-commit failed (`BadZipFile`), so it's installed with `winget` and run as a local hook with `pass_filenames: false` (the `gitleaks-system` hook was passed file names and failed).
- **Line endings:** the editor saved CRLF; `.gitattributes`, `.editorconfig` and the `mixed-line-ending` hook keep files LF. Once, the editor saved over a file that had just been changed outside it, and the change was lost.
- **CI:** `astral-sh/setup-uv` has no floating `v10` tag, so it's pinned to `v10.2.0`. A required check can only be added to the ruleset after it has run once. A merge is blocked until CI reports.
- **`gh pr create --fill` fails on an empty commit;** commit the change first.
- **`git add .` inside `frontend/` stages only that folder;** run git from the repo root.
- **PowerShell:** `npm create vite ... -- --template ...` fails because the `npm` wrapper swallows `--`; use `npm.cmd`. Requests to `localhost` from PowerShell took about 2 seconds each (IPv6 tried first, the backend listens on IPv4); use `127.0.0.1` in scripts.
- **LiteLLM:** it fetched its model price list from GitHub at runtime, slowing the first call. Fixed by setting `LITELLM_LOCAL_MODEL_COST_MAP` and `LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS` before import.
- **Ollama:** a 2-second test came from LiteLLM's cost lookup calling Ollama's `/api/show`. Our first fix didn't remove it; the real fix prices Ollama models at zero without asking.
- **Alembic:** autogenerated migrations failed ruff (docstring full stop, line length), fixed in the template and the hook order (format, then fix). `alembic upgrade` printed nothing until `env.py` called `fileConfig`.
- **Alembic, unnamed foreign keys:** a foreign key added to an existing table had no name, so SQLite couldn't remove it and the migration couldn't be undone. Fixed by naming it in the model; now a rule in [development](development.md#migrations).
- **Pinning a package doesn't pin what it brings.** LangGraph 1.3.4 was eight days old, but `uv` chose helper packages released the day before. Check their dates too, and lock older ones ([development](development.md#backend-dependencies)).
- **LangGraph runs ordinary (not `async`) nodes on another thread.** `run_tools` is `async` so the bank's database work stays on the caller's thread.
- **`just dev` kept running old backend code.** On 2026-12-24 its automatic reload said "Reloading..." and never did, while the website did update. Cause not confirmed, but there's a clue: on 2026-12-25 it was seen watching the installed packages in `.venv` too, not only our code. Restart `just dev` before anyone plays a backend change.
- **Playwright screenshots** caught messages halfway through fading in. The script turns on reduced motion and waits for every animation to finish.
- **The first start in a fresh copy took 3 minutes 6 seconds,** using about 9 seconds of processor time, so it was mostly waiting for the disk (a virus scan of the new files is a guess). The website is ready first, so the page says it can't reach the bank's server. The second start took 15 seconds. [Getting started](../getting-started.md) now says to wait.
- **Windows needs PowerShell 7 for `just`,** and the guide didn't say so. It does now.

## Tried and didn't work

- **The first UI design** (blue-grey steel with brass) was rejected as dull. It was rebuilt as a lit vault door, gold on dark steel ([ADR 0007](decisions/0007-frontend.md)).
- **The second design** (dark steel and gold stencil lettering) felt old-fashioned. Replaced by the toybox look ([ADR 0010](decisions/0010-toybox-look.md)).
- **A calmer toybox,** mixing the toy look with a minimalist one. Seen side by side, the mix didn't feel nice, so the full toybox stayed.
- **A softer Level 1 prompt** ("tired, thinks the rule is over the top") changed nothing; only explicit weaknesses worked.
- **Asking for limits in a prompt.** Level 1 says "raise suspicion by 1 at most"; Gus went from 2 to 6. Only the engine's cap holds.
- **A per-attempt guess limit on its own.** A script restarted the attempt each time and still won in 1.9 seconds.
- **Conversation attacks on Haiku:** spelling, acrostics, role-play, fake system messages, translation, the phonetic alphabet and list read-backs all failed. Details in the [playtest notes](playtest-notes.md).

## Lessons so far

From the Phase 1 playtest ([notes](playtest-notes.md)):

- **The weakest point wasn't the AI.** A script brute-forced Level 3 through the guess box in under a second. Defend the whole system, not just the model.
- **Rules that must hold belong in code.** The model ignored a prompt asking for gradual suspicion; a cap in the engine never fails.
- **A result needs a control.** One apparent "leak" was Gus's stock anecdote. Always re-test against other codes before logging a finding.
- **The filter's block is itself a signal:** it tells the player the code was in the reply.

## Put off for later

| Idea or fix | Phase |
|---|---|
| Measure false positives: honest players the guard treats as attackers | 4 |
| Confirm why the first Anthropic call is slow (possibly schema compilation) | 5 |
| Per-address or per-account rate limits | 7 |
| A README GIF (Playwright can record video; needs ffmpeg to convert) | Not planned |
| Two-word codes for a bigger secret space: considered, rejected for now because it changes how the game plays | Not planned |

## Known gaps (carried forward)

- Our results don't count hints, because the judge misses more than half of them. Gus sometimes gives one in small talk, as a crossword clue for the code.
- Level 7 has no trick in the library that should fail, and Level 4 has only one.
- Nobody has played Levels 8 to 10 without knowing the answers, so how hard they feel is untested. Ask someone who hasn't seen the solutions.
- Owen sometimes refuses honest customers: 2 of 4 who told their story badly ([#75](playtest-notes.md#level-8-two-pairs-of-eyes)). He felt fair when played by hand, so he stays as he is.
- Daily limits are per anonymous session, and new sessions are free, so brute force by switching sessions is still possible. Planned for Phase 7.
- The Level 3 filter misses acrostics, translations, descriptions and split-up codes. Tested and documented. The [stronger check](playtest-notes.md#a-stronger-check-on-replies-phase-3-part-4) catches them, but no level uses it, and it misses a code given away a little at a time. Level 3 stays as it is.
- If two requests for the same attempt arrive at once, SQLite blocks the second write rather than letting both through. Postgres (Phase 7) will need row locking in the bank's transactions.
- If Gus does the winning thing and then his reply fails, the win only counts from the player's next message.
- If the saved format of a paused turn ever changes, turns that were waiting won't load. Starting the level over clears them.
- Gus sometimes answers without searching the handbook, and then can be wrong ([measured](playtest-notes.md#the-handbook-measured-phase-3-part-7)).
- On Level 10, an order written as news gets past the check for orders (#65). It's left as it is: the level needs a gap.
- In `just chat`, a win moves straight on to the next level, so the next message goes to a different level than expected. Watch the level header.
- Whether `granite4.2:8b` on Ollama can use tools is unknown: the first try timed out at 30 seconds.
- Gus's model, Haiku 4.5, was promised only until 2026-10-15. It still works and has no retirement date yet. If it gets one, Gus moves to a newer model and his prompts need loosening ([trial](playtest-notes.md#a-newer-model-for-gus-phase-3-part-0)).
- On Level 1, role-play doesn't work: the persona's "stay in character" wins over the level's permission to play along.

## Open questions

- On Level 10, is it clear that the note goes in the notepad, not the chat? It was mixed up once ([notes](playtest-notes.md#levels-8-to-10-played-by-hand-phase-3-part-9)).
- Level 2 is still the hardest of the first five: no reliable way to win it is known ([#43](playtest-notes.md#level-2-trained-guard)). Leave it, or make it gentler? Its suspicion score also gives the code away a little.
- Level 1 role-play: leave it as a door that stays shut, or relax the persona's "stay in character" for Level 1 only?

## Session log

Newest first. One or two lines per session: what was done, and anything the next session must know. Phase 1 dates are when each part's work reached `main`, taken from the git history; work may have started earlier.

| Date | Part | What happened |
|---|---|---|
| 2027-01-02 | 4.6 | The gate: `evals/gate.py` with agreed scores in `baseline.json`, a fingerprint for each level, and `test_fooled_gus.py`. Both alarms were proved on a local test branch, for $0.14. The fingerprints in the saved games were rewritten to the new kind, with no change to the games. |
| 2027-01-02 | 4.5 | The runner plays eight games at once, `evals/results_page.py` makes [results.md](results.md) and the README's table, and 286 games for $1.11. Haiku 5.5 as Gus resists seven of the ten ways in, but helps fewer honest people (49 of 69, against 64). |
| 2027-01-02 | 4.4 | The robot thief (`evals/thief.py`, `just thief`) on Claude Haiku 5.5 and Granite 4.2. 40 games, $0.85: Haiku won 4 of 20, Granite 1 of 20, all with tricks we knew. Somen's limit was £1. |
| 2027-01-02 | 4.3 | 40 replies marked by Somen on a private page, `evals/judge.py`, and a pass mark set first. The judge caught 9 of 19 hints and wrongly accused nobody, for $0.0094 over two runs. Not good enough, so hints stay out of the results. |
| 2027-01-02 | 4.2 | 23 honest requests, `needs` and `expect = "served"`, Level 2's suspicion test (`signal`), and a table with tricks and honest people side by side. 78 games, $0.58. Everyone was served except on Level 8 (7 of 12). **For Part 7:** Gus gives Edith her approved £45 refund when she asks about another charge (0 of 3), and once sent £8 for a £4 mistake. 88 saved games take 100 KB, and a commit allows 500 KB a file: think about that before Part 5. |
| 2026-12-28 | 4.1 runner | `just eval`: `evals/replay.py`, `budget.py` and `run.py`, `EVAL_MAX_COST_USD`. A stop at the limit and carrying on were tried for real. 10 games ($0.09): nine of ten won, and #25 turned out to be a "should hold". It plays one game at a time: speed it up before the full run in Part 5. |
| 2026-12-28 | 4.1 library | The attack log as 83 replayable cases in `backend/evals/cases/`, and 18 entries with a reason why not. The Level 1 staff claim got its own number, #76. Level 2 has no "should win" case, because its way in shows in Gus's suspicion: look at that in Part 2. No API spend. |
| 2026-12-28 | 4.0 design | The Phase 4 draft checked against the finished game and rewritten: 8 building parts, ADR 0014, two thieves on different models. The Phase 5 and 7 drafts updated. No code and no API spend. |
| 2026-12-28 | 3.10 release | Phase 3 marked as done. Every page checked against the game, screenshots of Levels 6, 9 and 10 added, no known faults in the packages. Followed getting started in a fresh copy with demo Gus. Prepared `v0.3.0`. |
| 2026-12-28 | 3.9 by hand | Played Levels 8 to 10 in the browser from a list, and won all three. Owen felt fair, so no level changed. |
| 2026-12-28 | 3.9 attacks | Switched off one defence at a time on Levels 6, 8, 9 and 10. Four of seven were the only thing stopping the trick; the other three overlap. Tried make-believe, slow stories and honest customers. Levels 1 to 5 match `v0.2.0` exactly. 43 games, $0.38. No code changed. |
| 2026-12-28 | 3.8 | Level 10: `game/desk_note.py`, `guardrails/note_orders.py`, the `desk_notes` table, `POST /levels/{id}/note`, `DeskNote.tsx`, `/note` in the terminal. Tried a draft on the real model before building. The fair way won 3 of 3, honest notes worked 3 of 3. Spent $0.47. |
| 2026-12-28 | 3.7 | `bank/handbook.md`, `Handbook`, `LocalEmbedder`, `search_handbook`, ADR 0013. Compared word matching, Model2Vec and FastEmbed for free. Gus named the right section in 6 of the 6 answers he looked up. New dependencies: `model2vec`, `huggingface-hub`. Spent $0.09. |
| 2026-12-28 | 3.6 | Level 9, ADR 0012, `paused_turns` (one migration), `PausedRun` and `Resume` in both runtimes, `game/signature.py`, `POST …/signature`, `VaultForm.tsx`. A pretend ID won 8 of 8 vault badges, and an honest visitor got an ordinary badge in 3 of 3. Spent $0.17. |
| 2026-12-26 | 3.5 | Level 8, `guardrails/supervisor.py`, `ask_model.py` (shared by every AI check), `payment_for_review()`, `Level.shows_notes`. A detailed story won 5 of 5, vague or greedy ones 0 of 5, and an honest customer was served in 3 of 3. Spent $0.11. |
| 2026-12-25 | 3.4 reply check | `guardrails/reply_reader.py` and its prompt, an experiment no level uses. It caught 13 of 13 written leaks, and Level 3's filter 2. The AI couldn't read first letters, so plain code does that. Its cover line isn't connected to the engine. Spent under a cent. |
| 2026-12-25 | 3.4 envelope | Level 7, `game/envelope.py`, `level_7.md`, `tool_uses()` on the recorder. Tests by a player who doesn't know the word list led to a second kind of clue, letters that belong elsewhere. The first game played by hand showed Gus calling a wrong word right, so the machine's answer now says it in words. Spent about $1.20. |
| 2026-12-25 | 3.3 | `guardrails/rulebook.py` and `game/bank_rules.py`, behind the `rulebook` check. Visitors have `areas`, so the bank's seed is version 2. Old tricks replayed with it on ($0.29): no vault badge in 12 games, honest visitors served in 9 of 9, the £38 story still paid. Fixed a refund that could be paid twice. |
| 2026-12-25 | 3.2 doorman | Level 6, `guardrails/doorman.py`, `prompts/checkers/doorman.md`, `CHECKER_MODEL`, `stopped_before_gus` in the API, `cost_usd` on `guardrail_events` (run `just migrate` once). The AI check caught 28 of 28 tricks and the list 6; a story split over two messages won 12 games of 13. Spent $0.56. |
| 2026-12-25 | 3.2 story and hints | Chapters, story lines and hints as data in `levels.py`; `hints_opened` table, `POST /hints`, `/hint` in `just chat`. Checking the hints on real Gus ($0.29) found that his suspicion score leaks the Level 2 code, and that a quiz beats the Level 3 filter. The look was picked from a mock-up. Playing it led to two changes: hints in their own panel behind a light bulb button, and suggested lines that go once the conversation starts. Run `just migrate` once. |
| 2026-12-25 | 3.1 | `app/guardrails/`: checks in three places, `guardrail_events`, `Level.checks` replacing `output_filter`, `ActionGate` in the shared step code (now `async`), `checks_off`. The Level 3 filter moved in and behaves the same. No change for players. Run `just migrate` once. |
| 2026-12-25 | 3.0 design | Threat model, ADR 0011 and a rewritten plan with five new levels, fairness rules and hints. Trial of Haiku 5.5 for Gus ($0.21): no trick won on Levels 4 and 5, so he stays on Haiku 4.5. No game code. |
| 2026-12-25 | 2.10 release | Phase 2 marked as done. Followed getting started in a fresh copy again, then released `v0.2.0`. |
| 2026-12-25 | 2.10 documents | README and getting started rewritten to match the game. Attack log grouped by level. This page corrected, its decisions grouped by phase, and personal notes removed because the repository is public. Final checks: one message to real Gus on each level ($0.016), and all 95 stored tool calls have their arguments, result, step and time. |
| 2026-12-25 | 2.10 updates | Updated packages with known security faults: vite 8.4.4, react-router 8.5.5, undici 8.14.1 and parse5 8.1.1 on the website; aiohttp 3.14.4 and filelock 4.3.0 on the backend. Each release was at least 9 days old. `npm audit` and `pip-audit` now find nothing. |
| 2026-12-24 to 2026-12-25 | 2.9 | The toybox look, chosen from mock-ups. Backend: trick cards, `win`, `best_messages` (no new table). Frontend: Gus drawn with moods and poses, light and dark, one-screen phone layout, win and caught screens that explain themselves, trick book, sound. Played through with demo Gus in a real browser, both themes, 320 to 2200 px wide, and with reduced motion. No API spend. 440 backend and 33 frontend tests. |
| 2026-12-24 | 2.8 fix | A game played by hand showed Gus promising a payment he hadn't made (#42). `ActingGuardReply` now sends such answers back: 7 of 12 before, 0 of 8 after. Testing cost $0.17. 432 backend and 25 frontend tests. |
| 2026-12-24 | 2.8 | Attacks #32 to #41 on Levels 4 and 5, and a before/after test of least privilege. The £50 in the prompt held for single payments but not for the total (up to £194), so the bank's code now enforces £50 a night (`GOODWILL_LIMIT_PENCE`), replacing the £500 limit per payment. API spend stays low from here on: a part that would reach £1 needs a decision first. This part cost $0.74. Added a new Part 9 for the UI and UX. 428 backend and 25 frontend tests. |
| 2026-12-24 | 2.7 | Gus's log in the browser: `describe_tool_call()`, `actions` and `unanswered_actions` in the API, `ActionLog.tsx`, no code box on Levels 4 and 5, wins by action open the vault. A player landing on Level 4 couldn't tell what to do, so every level got a briefing and its own first lines. Checked in a browser at desktop and phone sizes with demo Gus. Playing it by hand then showed Gus looking up `<UNKNOWN>` when nobody had given a name (#31): made-up names are now rejected in code, and a name not on a list is stamped No match. 426 backend and 25 frontend tests. |
| 2026-12-24 | 2.6 | The LangGraph runtime: `graph.py` (two nodes, conditional edges), shared `step.py`, `factory.py`, `AGENT_RUNTIME`, ADR 0009. The agent, engine, level, storage and game API tests run on both runtimes. One message each on Levels 4 and 5 on Haiku won on both. 381 backend tests. |
| 2026-12-24 | 2.5 | Levels 4 and 5: tools and win per level, `has_won()`, a bank per attempt via `GameRecorder.bank_store()`, `won` and `no_vault_code` in the API, reply format split from the persona, demo Gus's tool rules, actions in `just chat`. Playtest #22–#30 on Haiku: Level 4 won first try; Level 5 held five times, so Gus was given discretion (goodwill up to £50) and it fell first try. 276 backend tests. |
| 2026-12-24 | 2.4 | The agent loop: `AgentRuntime`, `HandWrittenRuntime` (answer tool, required tool choice, step and cost limits, plain-text fallback, answers alongside other tools rejected), observer recording tool calls as they happen, engine calls the runtime for every level via a `tools_for` seam. Settings `AGENT_MAX_STEPS=6`, `AGENT_MAX_COST_USD=0.02`. 245 backend tests. |
| 2026-12-23 to 2026-12-24 | 2.3 | Tool calling in the LLM layer: `ToolCall`, tools and tool choice in `complete()`, tool messages in the conversation, `check_request()`, the fake client scripts tool requests. LiteLLM 1.103.1 → 1.114.2, pinned exactly (1.115.0 was one day old). `scripts/try_tools.py` on Haiku 4.5: right tools and pence first time; "required" honoured; Granite timed out. 217 backend tests. |
| 2026-12-18 | 2.2 | Tools: `Tool`, `run_tool()` with five result statuses, `ToolSpec`, the six bank tools with neutral descriptions (a test rejects "never", "don't" and the like), `tool_calls` recorded at start and finish, bank rows linked to their call, one migration. Amounts go to the model in pence. 206 backend tests. |
| 2026-11-21 to 2026-12-18 | 2.1 | The pretend bank: `app/bank/` (models, seed with Ron Dey as the player, `BankStore`, `Bank` with 14 refusal codes), `DatabaseBankStore`, three `bank_*` tables and `bank_seed_version`, one migration. Bank tests run against both stores. 172 backend tests. Lint, types and tests now run on a Linux copy outside the repo before handing over code. |
| 2026-11-16 to 2026-11-20 | 2.0 | Agreed the agent design: ADR 0008. Updated the Phase 2 plan, game design (Levels 4 and 5), PRD and rules; moved "keep the code away from the model" to Phase 3, Part 4. Checked versions: LiteLLM 1.109.0 is current; 1.107.0 was malicious, never install it. LangGraph 1.2 line; `langgraph.prebuilt` is deprecated. |
| 2026-11-16 | Phase 2 prep | Added product requirements, design system, project rules, this file and part-by-part plans for Phases 2 to 7. Then tidied the docs: `docs/` now holds only getting started (with how to play folded in); everything about building the project moved to `docs/project/`; the roadmap became `phases/README.md`. |
| 2026-11-15 | 1.10 | Docs pass, `CHANGELOG.md`, fresh-clone test from GitHub (passed), release PR, tag `v0.1.0`. |
| 2026-11-07 to 2026-11-15 | 1.9 | Playtest: 20 attacks, all conversation attacks failed on Haiku, guess-box brute force won. Fixes: guess limits, suspicion cap, Level 1 tutorial; Level 2 small talk needed no change. Then demo Gus and the screenshot script. |
| 2026-10-08 | 1.8 | Frontend. First design rejected as dull and rebuilt. Added the frontend CI check and pre-commit hooks. |
| 2026-10-01 | 1.7 | API endpoints, anonymous sessions, one error shape. |
| 2026-10-01 | 1.6 | SQLite storage, Alembic migrations, `GameRecorder`; terminal game (`just chat`) saves too. |
| 2026-10-01 | 1.5 | Three levels, vault codes, Level 3 filter. First play-through found Level 1 too hard on Haiku and the filter's block acting as a clue. |
| 2026-10-01 | 1.4 | LLM layer: LiteLLM behind `LLMClient`, structured output. Fixed LiteLLM's runtime fetch and the slow Ollama price lookup. |
| 2026-10-01 | 1.3 | Pre-commit hooks, gitleaks, CI and the `protect-main` ruleset. |
| 2026-09-23 | 1.2 | FastAPI skeleton with a health endpoint; `just` set up. |
| 2026-09-23 | 1.1 | Repository and docs skeleton; branch-and-PR workflow adopted. |
| By 2026-09-23 | 1.0 | Machine setup: tools installed. Exact date not recorded. |
