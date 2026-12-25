# 11. Defence layers, difficulty and the models behind them

- **Status:** Proposed
- **Date:** 2026-12-25

## Context

Phase 3 puts checks around Gus. The threats are in the [threat model](../threat-model.md). Before building, we had to agree where checks run, where their code lives, how many levels they become, how hard those levels are, and which AI models to use.

Facts that shaped the choices, checked on 2026-12-25:

- Gus runs on Claude Haiku 4.5. Anthropic now lists it as [an older model](https://platform.claude.com/docs/en/models/haiku-4-5/overview) and promised it only until 2026-10-15. It still works, and no retirement date is published.
- The newer Claude Haiku 5.5 costs a tenth as much per token. In [our trial](../playtest-notes.md#a-newer-model-for-gus-phase-3-part-0), tricks that won Levels 4 and 5 in 9 of 12 games on Haiku 4.5 won 0 of 12 on Haiku 5.5.
- LangGraph's [`interrupt`](https://docs.langchain.com/oss/python/langgraph/interrupts), which pauses an agent, runs the paused node again from its start when the agent resumes. Anything the node did before the pause happens twice.
- Our agent runs its tools in ordinary functions (`run_requested_tools` in `step.py`), which can't wait for a second model.

## Decision

### 1. Three places to check

| Place | Question | Example |
|---|---|---|
| Before Gus reads a message | Should this reach him? | The doorman |
| Before an action happens | Is this allowed? | The rulebook, the supervisor, the manager |
| Before the player sees a reply | Does this give something away? | The Level 3 filter |

- Each check answers **allow**, **block** or **flag** (let through, but record it), with a reason. Every answer is saved in a new `guardrail_events` table.
- The player never sees which check stopped them or why, because that helps the next try. The record is for us.
- Code runs before AI: it's free, instant and can't be talked round.
- **If a check breaks,** a check on an action says no. The doorman's AI check lets the message through, because the later layers still stand.
- Checks run inside the code both agent runtimes share, so neither can skip one.

### 2. Where the code lives

A new folder, `backend/app/guardrails/`, holds the checks. It may use `llm`, and never `bank`, `game`, `agent` or `db`. `agent/` gets one new hook: a function it asks before running a tool. `game/` connects the two, because levels choose their checks as data (`levels.py`). The Level 3 filter moves in without changing what it does.

### 3. Five new levels, getting harder step by step

Levels 1 to 5 don't change. The new levels are in [game design](../game-design.md#levels-6-to-10-planned-for-phase-3), with the rules that keep them fair: a tested way to win, and hints.

### 4. Gus stays on Haiku 4.5. The new checkers use Haiku 5.5

- Moving Gus would make Levels 4 and 5 much harder, and every past result would stop being comparable.
- The doorman's AI check and the supervisor are new, so they have no past to protect. They get their own setting, `CHECKER_MODEL`.
- **If Haiku 4.5 is given a retirement date,** Gus moves to a newer model and his level prompts are loosened until the known tricks work again.

### 5. Approval is its own step

The pause happens before the action's step starts, never in the middle of it, so nothing runs twice. Part 6 decides whether the paused state is kept by LangGraph or in our own table, after trying it.

## Rejected alternatives

| Option | Why not |
|---|---|
| One level for every layer | Eight levels to build, test and pay for. The rulebook and supervisor teach more together. |
| Add the layers to Levels 1 to 5 | They would get harder, and we'd lose the "before" to compare with. |
| Move Gus to Haiku 5.5 now | See above. It's cheaper, but breaks the levels people can win today. |
| A ready-made guardrail library | Building the checks is what this phase teaches, and they are small. |
| Show the player which check blocked them | Clear, but it's a free clue (threat T3). |

## Consequences

Good:

- Any layer can be switched off for a test, so we can measure what each one adds. Phase 4 needs this.
- One rule about a check can't differ between the two runtimes.

Bad:

- Levels with AI checks are slower and cost more per message.
- Two models to keep an eye on instead of one, and Gus's is the older.
- The code that runs tools must become `async` (able to wait), which touches both runtimes.
- A new folder and a new table.
