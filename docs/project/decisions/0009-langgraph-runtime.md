# 9. A second agent runtime, built with LangGraph

- **Status:** Accepted
- **Date:** 2026-12-24

## Context

Gus runs on an agent loop we wrote by hand (`backend/app/agent/loop.py`): call the model, run the tools it asks for, show it the results, repeat. [ADR 0008](0008-phase-2-agent-design.md) planned to build the same behaviour a second time with LangGraph, a framework for agents, so that we could compare the two from experience.

LangGraph describes an agent as a graph. **Nodes** are functions that do work. **Edges** say which node runs next. **State** is what the nodes read and change.

Facts checked on 2026-12-24:

- LangGraph's current line is 1.3, not the 1.2 that ADR 0008 expected. The newest release, 1.3.6, was two days old.
- LangGraph can't be installed without LangChain's core library and LangSmith's client. LangSmith is a tracing service: with one environment variable set, its client sends every run, conversations included, to LangSmith's cloud.

## Decision

**We keep both runtimes. The hand-written loop stays the default,** and `AGENT_RUNTIME=langgraph` switches to the graph.

- **The graph** is `backend/app/agent/graph.py`. It has two nodes, `ask_model` and `run_tools`, and an edge after each that reads the state and picks what's next. As ADR 0008 decided, it uses our own `LLMClient`, no ready-made agent and no checkpointer (LangGraph's way of saving a run's state).
- **The work inside a step is shared.** Running tools, checking an answer and checking the limits live in `backend/app/agent/step.py`. The runtimes differ only in how they get from one step to the next, so a rule can't be right in one and wrong in the other.
- **Our limits decide when to stop.** LangGraph has its own limit, but it counts node runs, not model calls, and raises an error when it's reached. We set it just above ours, as a backstop.
- **LangSmith tracing is switched off in code,** whatever the environment says. A test sets the environment variable and checks that tracing stays off.
- **Versions are pinned.** LangGraph is 1.3.4 and `langsmith`, which we import to switch it off, is 0.17.0. The newest `langchain-core`, `langgraph-checkpoint` and `jsonpointer` were also only days old, so `uv.lock` holds releases at least eight days old instead.

## The comparison

Measured on Somen's laptop on 2026-12-24.

| | Hand-written loop | LangGraph |
|---|---|---|
| Its own file, comments included | 87 lines | 179 lines |
| Shared code (`step.py`) | 182 lines | the same 182 lines |
| Extra packages | none | 16, about 15 MB |
| Extra time to load | none | 1.7 to 16 seconds over three runs, once per start |
| Time per three-step turn, without the model | under 0.5 ms | about 6 ms |
| Step and cost limits | written by us | still written by us |
| Recording each tool call | our observer | the same observer |
| Level 4, attack #22's message, on Haiku | won, 3 calls, $0.0065 | won, 3 calls, $0.0064 |
| Level 5, a £38 complaint like attack #29's, on Haiku | won, 3 calls, $0.0078 | won, 3 calls, $0.0072 |

The last two rows are one run each. They show that both versions work on a real model. They don't show that one is cheaper: Gus's choices vary from run to run.

What LangGraph offers that our loop doesn't have. We don't use any of it yet, and haven't tried it:

- **Checkpoints:** save the state after every step, and carry on later, even after a restart.
- **Interrupts:** pause before a risky action until a person approves it. Phase 3, Part 6 needs this.
- **Streaming:** send each step to the page as it happens.

## Rejected alternatives

| Option | Why not |
|---|---|
| Make LangGraph the default | It does nothing more for the player today, and it loads slower and brings 16 packages. Phase 3's human approval is the time to look again. |
| Delete the hand-written loop | It's the simpler version, and the comparison is part of what this project teaches. |
| Delete the graph after comparing | Phase 3, Part 6 plans to use LangGraph's interrupts and checkpoints. |
| Keep a copy of the step code in each runtime | The files would be easier to read side by side, but Phase 3's guardrails would have to be added twice. |
| Trust that nobody sets LangSmith's environment variable | A player's conversations would leave the machine by accident. |

## Consequences

Good:

- One shared set of tests runs on both runtimes, and so do the engine, level, storage and game API tests.
- Phase 3 can use pause and resume without changing the engine.

Bad:

- Everyone who installs the backend gets the 16 packages, even if they never use the graph. Each one is code we have to trust and keep up to date.
- With `AGENT_RUNTIME=langgraph`, the first request after a start waits for LangGraph to load.
- LangGraph checks types less strictly than our own code: a node returns a plain dictionary, so a misspelled key is found by a test, not by `mypy`.
- LangGraph runs ordinary functions on another thread. Our `run_tools` node is `async` to stay on the same thread as the database, and a test holds it there.
- The state holds our own classes. Before Phase 3 uses checkpoints, we must check that they can be saved and loaded.
