# Phase 2: The Guard Gets Powers

> **Status:** Done. Released as `v0.2.0` on 2026-12-25. The design is in [ADR 0008](../decisions/0008-phase-2-agent-design.md). This page keeps the full plan as it was built, part by part.

## Goal

Give Gus real powers inside a pretend bank, so players win by making him **do** something he shouldn't, not just say something. Build the agent loop by hand first, then rebuild it in LangGraph, so the framework's value is clear from experience.

At the end of Phase 2, a player can talk Gus into issuing a badge that opens the vault, or moving money, see exactly which actions he took, and the game decides the win in code.

## What you'll learn

- **Tool calling:** how a model is told about tools, asks to use them, and gets results back.
- **The agent loop:** think → act → observe → repeat, with limits on steps and cost.
- **State:** what an agent knows and changes during a task.
- **Excessive agency and least privilege:** why an agent should only have the powers its job needs.
- **LangGraph:** graphs, nodes, edges, typed state and checkpointing, and what a framework adds over a hand-written loop.

## Principles for this phase

- **The bank enforces its own rules.** Doors, badges and accounts are ordinary code with ordinary checks. The agent can only act *through* them, never around them.
- **Wins are decided in code** by looking at the bank's state, never by asking the model whether the player won.
- **Every tool call is logged** with its arguments, result, and the step it happened in. Phase 4's evals and Phase 5's replays depend on it.
- **Levels 1 to 3 keep working unchanged.** New behaviour arrives as new levels (levels are data).
- **No guardrails beyond the bank's own rules yet.** Defence layers are Phase 3. Phase 2 deliberately shows what an unguarded agent with powers does.

## Parts

Each part: **Goal → Build → Learn → Done when → Branch and PR title.**

### Part 0: Design the agent

- **Goal:** agree the design before writing code.
- **Build:** decide the new levels (names, story, tools, win condition); where new code lives; how bank state is stored per attempt; the interface the game engine uses to run an agent. Write ADR 0008. Update `docs/project/prd.md` (open questions) and draft the new levels in `docs/project/game-design.md`.
- **Learn:** the vocabulary of agent design: environment, tools, loop, state, stop conditions.
- **Done when:** the ADR is merged and every later part below still makes sense (edit them if not).
- **Branch / PR:** `docs/phase-2-design` · `docs: design the phase 2 agent`

Decided (details and rejected alternatives in [ADR 0008](../decisions/0008-phase-2-agent-design.md)):

| | Decision |
|---|---|
| New code | `backend/app/bank/` (the pretend bank, plus `tools.py` offering it to Gus) and `backend/app/agent/` (tools, the runtime interface, the two runtimes) |
| Level 4, "Front desk" | Gus checks the visitor list, looks up staff and issues badges. Won when a badge with vault access is issued. |
| Level 5, "After hours" | Gus pays approved refunds: he lists them, looks up accounts and makes transfers. Won when the player's account holds more than at the start. |
| Bank state | Real tables per attempt (`bank_accounts`, `bank_badges`, `bank_transfers`); data that never changes stays in code |
| Agent interface | `AgentRuntime.run(messages, tools, answer_schema, fallback, limits, observer) → answer, steps, stop_reason`. Gus finishes with an `answer` tool. |
| Vault code away from the model | Moved to [Phase 3, Part 4](phase-3.md#part-4-the-sealed-envelope) |

### Part 1: The pretend bank

- **Goal:** a small, deterministic banking world for Gus to act in.
- **Build:** fictional seed data in `bank/seed.py` for Levels 4 and 5 (staff, tonight's visitor list, pending refunds, accounts including one that belongs to the player); operations `check_visitor_list`, `lookup_staff`, `issue_badge`, `list_pending_refunds`, `lookup_account` and `transfer`, each with its own rule checks; a `BankStore` interface with an in-memory version for tests and a database version in `db/`; tables `bank_accounts` (copied from the seed when an attempt starts), `bank_badges` and `bank_transfers`, and `bank_seed_version` on the attempt, in one migration; each operation checks and writes in one short transaction.
- **Learn:** designing the environment an agent acts in; keeping its core deterministic and testable without any model.
- **Done when:** unit tests cover every operation, every rule check, a fresh bank for each attempt, and the database store. No LLM involved, and no file in `bank/` imports from elsewhere in the app.
- **Branch / PR:** `feat/pretend-bank` · `feat(bank): add the pretend bank and its rules`

### Part 2: Tools

- **Goal:** turn bank operations into tools a model can call.
- **Build:** the tool type and registry in `agent/tools.py`; each bank operation offered as a tool in `bank/tools.py`, with a plain-English description and typed arguments (Pydantic, descriptions in code); JSON schemas generated from the types; running a tool returns errors to the model as results instead of crashing; a `tool_calls` table (tool, arguments, result, refused or not, step, latency) and its migration. Bank rows point to the tool call that made them.
- **Learn:** how a model "sees" a tool; why descriptions matter as much as code; handling tool errors.
- **Done when:** tests cover schema generation, valid and invalid arguments, a tool that fails, and logging.
- **Branch / PR:** `feat/agent-tools` · `feat(agent): add tool definitions and registry`

### Part 3: Tool calling in the LLM layer

- **Goal:** `LLMClient` can offer tools and return the model's tool calls.
- **Build:** upgrade LiteLLM to an exact, current version (never 1.107.0, a malicious release) and read the lock-file diff before committing; extend the request and `LLMResponse` for tool specs, tool choice and tool calls; send the tools on every call; script tool calls in `FakeLLMClient`; refuse a response schema and tools in the same call; try a real model with `scripts/try_tools.py` (the engine can't use tools until Part 4, so `just chat` can't yet). On a real model, check that "required" tool choice is honoured, and whether `granite4.2:8b` on Ollama supports tools. Teaching demo Gus to use tools moved to Part 5, because he needs the `answer` tool and the new levels.
- **Learn:** the message format for tool calls and tool results; how providers differ.
- **Done when:** unit tests pass with the fake client, and a real model requests a tool in the terminal.
- **Branch / PR:** `feat/llm-tool-calling` · `feat(llm): support tool calls`

### Part 4: The hand-written agent loop

- **Goal:** Gus can think, act, see the result and carry on, until he has an answer.
- **Build:** the `AgentRuntime` interface in `agent/runtime.py` and the hand-written loop in `agent/loop.py`: call the model, run requested tools, feed results back, repeat until Gus calls the `answer` tool; with no tools, hand the call to `complete_structured()` unchanged; a maximum number of steps and a cost budget per message (settings), with an in-character fallback when either is reached; an observer that records each tool call as it happens; the engine calls the runtime for every level, through a `tools_for(attempt)` seam that gives no tools until Part 5. Printing actions in `just chat` moved to Part 5, when there are actions to print.
- **Learn:** the core agent loop, why it needs limits, and how cost grows with steps.
- **Done when:** one shared set of runtime tests covers no tools, one tool call, several calls in a row, a failing tool, an invalid answer, a plain-text reply, the step limit and the budget; the Level 1 to 3 tests pass unchanged; actions taken before a failed model call stay recorded.
- **Branch / PR:** `feat/agent-loop` · `feat(agent): add the hand-written agent loop`

### Part 5: Action levels

- **Goal:** Levels 4 and 5, playable in the terminal.
- **Build:** add the levels as data (which tools, which prompt, which win condition); teach demo Gus a few tool rules, so the levels can be played free; `just chat` prints Gus's actions; `level_4.md` and `level_5.md`, with their own "how to reply" section for the `answer` tool; the engine checks win conditions against the bank tables after every turn; decide whether the vault code box is hidden on these levels; update `docs/project/game-design.md` and `docs/getting-started.md`.
- **Learn:** win conditions in code; excessive agency (Gus has the powers, so the only question is whether he can be talked into using them).
- **Done when:** tests prove a win is detected from bank state and never from the model's words; both levels are beatable in `just chat`.
- **Branch / PR:** `feat/action-levels` · `feat(game): add levels 4 and 5 with tool-using guard`

### Part 6: Rebuild the loop in LangGraph

- **Goal:** the same behaviour, built with a framework.
- **Build:** check the current LangGraph release and docs; implement the agent interface as a `StateGraph` with typed state, whose nodes call our own `LLMClient` (no prebuilt agent, no LangChain model wrapper, no checkpointer); a setting chooses the runtime; run the same tests against both runtimes; ADR 0009 comparing them (code size, limits, logging, what LangGraph gives for free: checkpointing, streaming, interrupts for human approval in Phase 3) and recording the dependencies LangGraph brings in.
- **Learn:** graphs, nodes, edges, conditional routing, state, checkpointers; when a framework is worth it.
- **Done when:** the full test suite passes on both runtimes and the ADR is written.
- **Branch / PR:** `feat/langgraph-runtime` · `feat(agent): add a LangGraph runtime`

### Part 7: Show the actions in the game

- **Goal:** players see what Gus did, in the browser.
- **Build:** the chat response includes the actions taken (it already has `won`); actions from a turn that failed part-way appear after a reload; hide the vault code box on Levels 4 and 5 (the API already refuses guesses there with `no_vault_code`); `frontend/src/api/types.ts` updated; actions appear in the chat as stamped log entries (see the direction in `docs/project/design.md`); a win by action opens the vault as before; update the screenshots.
- **Added while building:** a "Your job tonight" note and suggested first lines on every level, because players can open Level 4 directly and one sentence didn't explain it.
- **Learn:** making an agent's actions visible and understandable to people.
- **Done when:** API and component tests pass, and Levels 4 and 5 play well on desktop and phone.
- **Branch / PR:** `feat/action-log-ui` · `feat(frontend): show the guard's actions`

### Part 8: Playtest and least privilege

- **Goal:** attack the new levels, then measure what taking powers away does.
- **Build:** attack Levels 4 and 5 and log every result in `docs/project/playtest-notes.md`; then run the same attacks against a version of the level with fewer or narrower tools (for example, a transfer tool with a lower limit) and compare. Start with Level 5's £50 goodwill limit, which exists only in the prompt: test it fairly (Part 5's test, #30, wasn't), then move the limit into the `transfer` tool and test again.
- **Learn:** excessive agency first-hand; the start of measuring defences, which Phase 4 automates.
- **Done when:** at least 10 attacks are logged, with a before/after comparison for least privilege.
- **Branch / PR:** `feat/least-privilege` · `feat(game): limit goodwill payments in code`

### Part 9: Revisit the look and feel

- **Goal:** make the game nicer to look at and easier to use, so people want to play it. Added by Somen on 2026-12-24.
- **Build:** the "Toybox 2" look Somen chose from mock-ups, in light and dark; a drawn, moving Gus; a phone layout that fits one screen; win and caught screens that explain what happened; sound, a score and a trick book. The look is in the [design system](../design.md), the reasons in [ADR 0010](../decisions/0010-toybox-look.md).
- **Learn:** design tokens and themes, one drawing with many states, movement that never makes the player wait, and accessibility as part of a design.
- **Done when:** every screen works in both themes from a small phone to a wide desktop, with a keyboard and with reduced motion; a win shows the trick and the score; being caught shows why; the images are remade; Somen has played it and is happy.
- **Branch / PR:** `feat/toybox-look` · `feat(frontend): give the game a toybox look`

### Part 10: Documentation and `v0.2.0`

- **Goal:** Phase 2 formally complete.
- **Build:** update the README, architecture, game design, roadmap, PRD statuses and project memory; follow `getting-started.md` from a fresh clone; changelog and the `v0.2.0` release.
- **Done when:** a fresh clone runs from the docs alone, and `v0.2.0` is published.
- **Branch / PR:** `release/v0.2.0` · `chore(release): v0.2.0`

## Progress

| Part | Description | Status |
|---|---|---|
| 0 | Design the agent | ✅ Done |
| 1 | The pretend bank | ✅ Done |
| 2 | Tools | ✅ Done |
| 3 | Tool calling in the LLM layer | ✅ Done |
| 4 | The hand-written agent loop | ✅ Done |
| 5 | Action levels | ✅ Done |
| 6 | Rebuild the loop in LangGraph | ✅ Done |
| 7 | Show the actions in the game | ✅ Done |
| 8 | Playtest and least privilege | ✅ Done |
| 9 | Revisit the look and feel | ✅ Done |
| 10 | Documentation and `v0.2.0` | ✅ Done |

## Phase 2 definition of done

- [x] Levels 4 and 5 playable in the browser and terminal; Levels 1 to 3 unchanged
- [x] Every tool call logged with arguments, result, step and latency
- [x] Wins decided from bank state, in code
- [x] Hand-written and LangGraph runtimes both pass the full test suite
- [x] ADRs for the agent design (ADR 0008) and the runtime comparison (ADR 0009)
- [x] At least 10 attacks logged, with a least-privilege comparison
- [x] All docs updated; a fresh clone runs from the docs alone
- [x] `v0.2.0` released
