# 12. Pausing Gus for approval, in our own table

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

On Level 9, a badge that opens the vault needs the manager's signature. So Gus's turn has to stop in the middle, wait, and carry on later. Three things must be true:

- The pause survives a server restart.
- Asking twice, or pressing the button twice, never does the action twice.
- It works with both agent runtimes, because the hand-written loop is the default ([ADR 0009](0009-langgraph-runtime.md)).

LangGraph has a pause built in. A function calls `interrupt()`, a checkpointer (the part that saves a run's state) stores it, and the run carries on when an answer arrives. We tried it before choosing.

## The trial

Run on 2026-12-28 with LangGraph 1.3.4 and `langgraph-checkpoint-sqlite` 3.2.0, in a throwaway script with one step that looks something up, pauses, then issues a badge. No model was called.

| What we tried | What happened |
|---|---|
| Pause, end the program, answer from a new one | It carried on. The pause survives a restart |
| The work before the pause, in the same step | **It ran again.** LangGraph restarts the step from its beginning, as its documentation says |
| Answer a second time, later | Nothing ran twice. It returned the saved result |
| Two answers at the same moment | **Two badges.** Nothing stopped both from running |

## Decision

**We save the pause ourselves, in one table, `paused_turns`.**

- **The runtime stops before the action.** The gate that every action passes through can now answer "wait" as well as "allow" and "block". Then the run ends, and hands back what it needs to carry on: the conversation, the steps so far, and the results of any tools that already ran.
- **Carrying on starts from that point.** Tools that ran before the pause aren't run again. Their saved results are used.
- **An answer is claimed first.** One database update marks the pause as answered, and only one request can succeed. It's saved before the action runs. So if the server stops at the worst moment, the action may never happen, but it can't happen twice.
- **Both runtimes share this code,** in `backend/app/agent/step.py`.

## Rejected alternatives

| Option | Why not |
|---|---|
| LangGraph's `interrupt()` and a checkpointer | It needs one more package, and works only with the graph. We would still have to write the claim, and split up the step so that nothing runs twice. |
| Make LangGraph the default runtime | It would remove one of those objections, not the others. |
| Keep the paused run in memory | A restart would lose it. |
| No real pause: refuse the action, and let Gus ask again once it's signed | Simpler, but the model would have to repeat the request exactly. It might change the name or the reason after the signature. |

## Consequences

Good:

- What was signed is exactly what runs: the saved request, not a new one from the model.
- No new package.

Bad:

- We maintain the saved format. A pause saved by an older version of the game may not load in a newer one.
- LangGraph saves every step, so it can also recover from a crash in the middle of a turn. Ours saves only at a pause.
