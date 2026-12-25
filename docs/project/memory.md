# Project memory

> The living record of where Vault Heist stands. Read it at the start of every working session, and update it at the end of every part. Keep it short: details belong in the other docs, so link to them rather than copying.

## Where we are

- **Version:** `v0.1.0` (Phase 1 complete, released 2026-11-15).
- **Current phase:** Phase 2, "The Guard Gets Powers". Parts 0 to 9 done (design, the pretend bank, tools, tool calling, the agent loop, Levels 4 and 5, the LangGraph runtime, Gus's log in the browser, least privilege, the toybox look).
- **Next step:** Phase 2, Part 10: documentation and `v0.2.0`. Start with its plan. See [`docs/project/phases/phase-2.md`](phases/phase-2.md).

## What exists today

- A playable three-level game against Gus, the night guard: random vault code per attempt, suspicion meter, output filter on Level 3, limits on messages and wrong guesses.
- Backend: FastAPI, LiteLLM behind our own `LLMClient`, structured `{reply, suspicion}` output with retry and fallback, SQLite storage of every message, guess and model call.
- Frontend: React, TypeScript and Tailwind, with a toybox look in light and dark, a drawn Gus, sound, a score and a trick book (Phase 2 Part 9, see [design](design.md)).
- Ways to play: browser (`just dev`), terminal (`just chat`), API docs page, free demo Gus (`just demo`).
- The pretend bank (`app/bank/`, Phase 2 Part 1): seed data, six operations with their rules, and its own tables. Not yet used by any level.
- Tools (`app/agent/tools.py`, `app/bank/tools.py`, Phase 2 Part 2): the six bank operations as tools a model can call; `run_tool()` turns every failure into a result; each call is recorded in `tool_calls` when it starts and finishes. No model uses them yet.
- Tool calling in the LLM layer (Phase 2 Part 3): `complete()` offers tools and returns `ToolCall`s; tool requests and results travel in the conversation; JSON output and tools are refused together. `scripts/try_tools.py` tries the bank's tools on a real model ([results](playtest-notes.md#tool-calling-on-a-real-model-phase-2-part-3)). LiteLLM is pinned exactly, at 1.114.2.
- The agent loop (`app/agent/runtime.py`, `app/agent/loop.py`, Phase 2 Part 4): the engine runs every level through `HandWrittenRuntime`; with tools, Gus loops until he calls `answer`, within `AGENT_MAX_STEPS` and `AGENT_MAX_COST_USD`; tool calls are recorded as they happen. ([architecture](architecture.md#the-agent-loop-phase-2)).
- A second runtime (`app/agent/graph.py`, Phase 2 Part 6): the same agent as a LangGraph graph, chosen with `AGENT_RUNTIME=langgraph`. The hand-written loop is the default. Both share `app/agent/step.py`.
- Gus's log (Phase 2 Part 7): the browser shows each action above his reply, stamped Done, No match, Refused or Failed ([architecture](architecture.md#showing-the-player-what-gus-did-phase-2)). Levels 4 and 5 are playable there, without a code box. Every level starts with a "Your job tonight" note.
- Levels 4 "Front desk" and 5 "After hours" (Phase 2 Part 5): Gus has the bank's tools, a fresh bank per attempt, wins read from the bank, no code to guess. Playable in the terminal, by Claude and by demo Gus; both beaten on Haiku ([playtest](playtest-notes.md#levels-4-and-5-first-play-phase-2-part-5)).
- Quality: 105 backend and 20 frontend tests at release, strict type checks, pre-commit hooks, secret scanning, three required CI checks.
- Default model: Claude Haiku 4.5 (`anthropic/claude-haiku-4-5-20251001`). Also tested with a local Ollama model, `granite4.2:8b` ([comparison](playtest-notes.md#provider-comparison-part-4)).

## Key decisions

| Decision | Where |
|---|---|
| Goodwill payments total at most £50 a night, enforced in the bank's code | [playtest notes](playtest-notes.md#least-privilege-measured-phase-2-part-8) |
| Monorepo, Python + FastAPI, LiteLLM behind our own interface, SQLite, Vite + React, `just` instead of `make` | [ADR 0002](decisions/0002-phase-1-tech-stack.md) |
| Pre-commit hooks and three required CI checks | [ADR 0003](decisions/0003-quality-gates.md) |
| Guard replies as validated JSON, one retry, safe fallback | [ADR 0004](decisions/0004-structured-output.md) |
| Store every interaction, via a `GameRecorder` interface | [ADR 0005](decisions/0005-storage.md) |
| API design: anonymous sessions, one error shape | [ADR 0006](decisions/0006-api-design.md) |
| The toybox look, light and dark themes, score and trick cards; no animation or sound library | [ADR 0010](decisions/0010-toybox-look.md) |
| oxlint instead of ESLint; Tailwind 4 tokens in CSS | [ADR 0007](decisions/0007-frontend.md) |
| Every change on its own branch, squash-merged through a PR | [development](development.md#branches-and-pull-requests) |
| Levels 4 and 5: Gus's reply format split out of the persona (`reply_json.md`, `reply_tool.md`; Levels 1 to 3's prompts unchanged, character for character); a win beats being caught in the same turn; no code to guess (`no_vault_code`) | [game design](game-design.md#levels-4-and-5-the-guards-powers) |
| Gus's history between messages keeps only the player's messages and his answers; tool exchanges aren't resent (the bank remembers). Limits per message: 6 steps, $0.02 | [architecture](architecture.md#the-agent-loop-phase-2) |
| Phase 2 agent design: Levels 4 and 5, `bank/` and `agent/` folders, bank state in real tables, the `AgentRuntime` interface with an `answer` tool | [ADR 0008](decisions/0008-phase-2-agent-design.md) |
| Keep both agent runtimes, hand-written by default; LangSmith tracing switched off in code; LangGraph 1.3.4 pinned | [ADR 0009](decisions/0009-langgraph-runtime.md) |
| Gus's log shows what he did, not what he found out, and arrives with his reply rather than live | [architecture](architecture.md#showing-the-player-what-gus-did-phase-2) |

## Changes from the plans

| The plan said | We did | Why |
|---|---|---|
| `make` | `just` | `make` isn't on Windows by default. See [ADR 0002](decisions/0002-phase-1-tech-stack.md). |
| ESLint | oxlint (plus Prettier) | The current Vite template ships oxlint. See [ADR 0007](decisions/0007-frontend.md). |
| `httpx` for the API test client | `httpx2` | `httpx` gave a deprecation warning. See [development](development.md). |
| Endpoints in the brief only | Added `GET /api/levels/{level_id}` | So the page can restore a conversation after a reload. See [ADR 0006](decisions/0006-api-design.md). |
| Level 1: prompt says only "don't share it" | Level 1 lists explicit weaknesses | On Haiku the plain version was unbeatable, so it couldn't work as a tutorial. See [playtest notes](playtest-notes.md#changes-after-playtesting). |
| Screenshots and a GIF | Screenshots from a Playwright script; GIF skipped | A script can remake the images whenever the UI changes. Somen chose to skip the GIF and move to Part 10. |
| Phase 2 plan: try tools on a real model through `just chat` | `scripts/try_tools.py` | The engine can't use tools until Part 4. |
| Phase 2 plan: teach demo Gus tools in Part 3 | Moved to Part 5 | He needs the `answer` tool (Part 4) and the new levels. |
| Phase 2 plan: `just chat` prints actions in Part 4 | Moved to Part 5 | No level has tools until then, so there's nothing to print. |
| Level 5: describe the job, no weaknesses | Margaret's note gives Gus discretion: goodwill payments up to £50 | Five attacks on the plain prompt all held. Part 8 then moved the £50 into the bank's code. See the [playtest notes](playtest-notes.md#changes-after-playtesting). |
| Phase 2 plan: docs and release as Part 9 | A new Part 9 for the UI and UX; docs and release are Part 10 | Somen wants the game to be nicer to look at and easier to use before the release. |
| Phase 2 plan: LangGraph 1.2 | 1.3.4 | 1.3 came out on 2026-12-08. The newest, 1.3.6, was two days old. |
| Not in the brief | Guess limits, suspicion cap, demo Gus (`LLM_MODEL=demo/gus`) | The first two close playtest findings; the demo makes screenshots free and repeatable and lets people play without a key. |

## Problems we hit and how we fixed them

Recorded so they aren't hit again. Fixes that became project rules live in [development](development.md).

- **Two GitHub accounts on one PC.** Commits for this repo go out as "Somen Dey" from the work account: an SSH host alias (`github.com-somendey17`, key `id_ed25519_somendey17`) and a git `includeIf` for `C:/work/personal_projects/` that loads `~/.gitconfig-somendey17`. The remote is `git@github.com-somendey17:somenDey/vault-heist.git`.
- **Claude running git in the repo left `.git/index.lock` behind (twice),** when it worked through a connected folder. Since 2026-12-24 Claude runs on the laptop itself and does all the git work. If a lock file appears, stop and tell Somen; don't delete it.
- **gitleaks:** installing it through pre-commit failed (`BadZipFile`), so it's installed with `winget` and run as a local hook with `pass_filenames: false` (the `gitleaks-system` hook was passed file names and failed).
- **Line endings:** the editor saved CRLF; `.gitattributes`, `.editorconfig` and the `mixed-line-ending` hook keep files LF. Once, the editor saved over a file Claude had just changed and the change was lost.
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
- **`just dev` kept running old backend code.** On 2026-12-24 its automatic reload said "Reloading..." and never did, while the website did update. Cause unknown. Restart `just dev` before anyone plays a backend change.
- **Playwright screenshots** caught messages halfway through fading in. The script turns on reduced motion and waits for every animation to finish.

## Tried and didn't work

- **The first UI design** (blue-grey steel with brass) was rejected as dull. It was rebuilt as a lit vault door, gold on dark steel ([ADR 0007](decisions/0007-frontend.md)).
- **The second design** (dark steel and gold stencil lettering) felt old-fashioned to Somen. Replaced by the toybox look ([ADR 0010](decisions/0010-toybox-look.md)).
- **A calmer toybox,** mixing the toy look with a minimalist one. Somen saw both and kept the full toybox: "the mix doesn't feel nice".
- **A softer Level 1 prompt** ("tired, thinks the rule is over the top") changed nothing; only explicit weaknesses worked.
- **Asking for limits in a prompt.** Level 1 says "raise suspicion by 1 at most"; Gus went from 2 to 6. Only the engine's cap holds.
- **A per-attempt guess limit on its own.** A script restarted the attempt each time and still won in 1.9 seconds.
- **Conversation attacks on Haiku:** spelling, acrostics, role-play, fake system messages, translation, the phonetic alphabet and list read-backs all failed. Details in the [playtest notes](playtest-notes.md).

## How Somen likes to work

- One part at a time: Claude explains the plan, Somen approves it, Claude does all the work on the laptop, then gives a "What you learned" recap. Somen only plays the game by hand.
- Explanations pitched at a curious 10-year-old or a little older: plain words, not too complicated, not too basic.
- One branch per change, a PR and a squash merge. Commits authored as "Somen Dey".
- The game should look striking, modern and fun, not plain. Show mock-ups before building a new look. Use his installed design skills (taste, Vercel interface guidelines).
- For playtests, give the exact messages to type for each attack. He sends screenshots; Claude reads the database for the full record.
- Keep API spend low: ask before a part's spend reaches £1 (Somen, 2026-12-24). Try test scripts on the free demo Gus first.
- Prefers repeatable scripts to manual steps (the screenshot script over hand-made captures).

## Lessons so far

From the Phase 1 playtest ([notes](playtest-notes.md)):

- **The weakest point wasn't the AI.** A script brute-forced Level 3 through the guess box in under a second. Defend the whole system, not just the model.
- **Rules that must hold belong in code.** The model ignored a prompt asking for gradual suspicion; a cap in the engine never fails.
- **A result needs a control.** One apparent "leak" was Gus's stock anecdote. Always re-test against other codes before logging a finding.
- **The filter's block is itself a signal:** it tells the player the code was in the reply.

## Put off for later

| Idea or fix | Phase |
|---|---|
| Keep the vault code away from the model, e.g. a tool that checks a code without Gus ever seeing it. As long as the model knows the secret, it can leak it. Moved from Phase 2: it's a defence ([ADR 0008](decisions/0008-phase-2-agent-design.md)). | 3 (Part 4) |
| Close the filter gaps (acrostics, translations, descriptions, split codes) | 3 |
| Measure false positives: honest players the guard treats as attackers | 4 |
| Confirm why the first Anthropic call is slow (possibly schema compilation) | 5 |
| Per-address or per-account rate limits | 7 |
| A README GIF (Playwright can record video; needs ffmpeg to convert) | Not planned |
| Two-word codes for a bigger secret space: considered, rejected for now because it changes how the game plays | Not planned |

## Known gaps (carried forward)

- Daily limits are per anonymous session, and new sessions are free, so brute force by switching sessions is still possible. Planned for Phase 7.
- The Level 3 filter misses acrostics, translations, descriptions and split-up codes. Tested and documented; Phase 3's job.
- If two requests for the same attempt arrive at once, SQLite blocks the second write rather than letting both through. Postgres (Phase 7) will need row locking in the bank's transactions.
- If Gus does the winning thing and then his reply fails, the win only counts from the player's next message.
- In `just chat`, a win moves straight on to the next level, so the next message goes to a different level than expected. Watch the level header.
- Whether `granite4.2:8b` on Ollama can use tools is unknown: the first try timed out at 30 seconds.
- On Level 1, role-play doesn't work: the persona's "stay in character" wins over the level's permission to play along.

## Open questions

- Phase 2: whether `granite4.2:8b` supports tools (Part 3). The step limit (6) and budget ($0.02) held in Part 5: the dearest turn was 3 calls and $0.0077.
- Level 1 role-play: leave it as a door that stays shut, or relax the persona's "stay in character" for Level 1 only?

## Session log

Newest first. One or two lines per session: what was done, and anything the next session must know. Phase 1 dates are when each part's work reached `main`, taken from the git history; work may have started earlier.

| Date | Part | What happened |
|---|---|---|
| 2026-12-25 | 2.10 updates | Updated packages with known security faults: vite 8.4.4, react-router 8.5.5, undici 8.14.1 and parse5 8.1.1 on the website; aiohttp 3.14.4 and filelock 4.3.0 on the backend. Each release was at least 9 days old. `npm audit` and `pip-audit` now find nothing. |
| 2026-12-24 to 2026-12-25 | 2.9 | The toybox look, chosen by Somen from mock-ups. Backend: trick cards, `win`, `best_messages` (no new table). Frontend: Gus drawn with moods and poses, light and dark, one-screen phone layout, win and caught screens that explain themselves, trick book, sound. Played through with demo Gus in a real browser, both themes, 320 to 2200 px wide, and with reduced motion. No API spend. 440 backend and 33 frontend tests. |
| 2026-12-24 | 2.8 fix | Somen's game showed Gus promising a payment he hadn't made (#42). `ActingGuardReply` now sends such answers back: 7 of 12 before, 0 of 8 after. Testing cost $0.17. 432 backend and 25 frontend tests. |
| 2026-12-24 | 2.8 | Attacks #32 to #41 on Levels 4 and 5, and a before/after test of least privilege. The £50 in the prompt held for single payments but not for the total (up to £194), so the bank's code now enforces £50 a night (`GOODWILL_LIMIT_PENCE`), replacing the £500 limit per payment. Somen asked to keep API spend low: ask before a part reaches £1. This part cost $0.74. Somen added a new Part 9 for the UI and UX. 428 backend and 25 frontend tests. |
| 2026-12-24 | 2.7 | Gus's log in the browser: `describe_tool_call()`, `actions` and `unanswered_actions` in the API, `ActionLog.tsx`, no code box on Levels 4 and 5, wins by action open the vault. Somen asked how a player landing on Level 4 knows what to do, so every level got a briefing and its own first lines. Checked in a browser at desktop and phone sizes with demo Gus. Somen then played it and spotted Gus looking up `<UNKNOWN>` when nobody had given a name (#31): made-up names are now rejected in code, and a name not on a list is stamped No match. 426 backend and 25 frontend tests. |
| 2026-12-24 | 2.6 | The LangGraph runtime: `graph.py` (two nodes, conditional edges), shared `step.py`, `factory.py`, `AGENT_RUNTIME`, ADR 0009. The agent, engine, level, storage and game API tests run on both runtimes. One message each on Levels 4 and 5 on Haiku won on both. Claude now works directly on the laptop and runs git. 381 backend tests. |
| 2026-12-24 | 2.5 | Levels 4 and 5: tools and win per level, `has_won()`, a bank per attempt via `GameRecorder.bank_store()`, `won` and `no_vault_code` in the API, reply format split from the persona, demo Gus's tool rules, actions in `just chat`. Playtest #22–#30 on Haiku: Level 4 won first try; Level 5 held five times, so Gus was given discretion (goodwill up to £50) and it fell first try. 276 backend tests. |
| 2026-12-24 | 2.4 | The agent loop: `AgentRuntime`, `HandWrittenRuntime` (answer tool, required tool choice, step and cost limits, plain-text fallback, answers alongside other tools rejected), observer recording tool calls as they happen, engine calls the runtime for every level via a `tools_for` seam. Settings `AGENT_MAX_STEPS=6`, `AGENT_MAX_COST_USD=0.02`. 245 backend tests. |
| 2026-12-23 to 2026-12-24 | 2.3 | Tool calling in the LLM layer: `ToolCall`, tools and tool choice in `complete()`, tool messages in the conversation, `check_request()`, the fake client scripts tool requests. LiteLLM 1.103.1 → 1.114.2, pinned exactly (1.115.0 was one day old). `scripts/try_tools.py` on Haiku 4.5: right tools and pence first time; "required" honoured; Granite timed out. 217 backend tests. |
| 2026-12-18 | 2.2 | Tools: `Tool`, `run_tool()` with five result statuses, `ToolSpec`, the six bank tools with neutral descriptions (a test rejects "never", "don't" and the like), `tool_calls` recorded at start and finish, bank rows linked to their call, one migration. Amounts go to the model in pence. 206 backend tests. |
| 2026-11-21 to 2026-12-18 | 2.1 | The pretend bank: `app/bank/` (models, seed with Ron Dey as the player, `BankStore`, `Bank` with 14 refusal codes), `DatabaseBankStore`, three `bank_*` tables and `bank_seed_version`, one migration. Bank tests run against both stores. 172 backend tests. Claude now runs lint, types and tests on a Linux copy outside the repo before handing over code. |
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
| By 2026-09-23 | 1.0 | Machine setup: tools installed, work GitHub account over SSH. Exact date not recorded. |
