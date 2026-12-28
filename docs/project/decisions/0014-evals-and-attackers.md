# 14. How the game is tested against tricks, and who does the attacking

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

Phase 4 replaces testing by hand with **evals**: repeatable tests for a system whose answers vary from run to run. Before building, we had to agree what a good result is, where the code lives, which tool runs it, who pays, and which AI plays the attacker.

Facts that shaped the choices, checked on 2026-12-28:

- Every level has one gap on purpose. A success rate of zero would mean a broken game.
- The game engine already runs without the website or the database, and can switch off any check (`checks_off`). It can't yet do that when built from the settings, and by default it doesn't add up what the checkers cost.
- Two current eval tools were compared on paper, not tried: [Inspect](https://pypi.org/project/inspect-ai/) 0.3.298 (Python, from the UK AI Security Institute) and [promptfoo](https://github.com/promptfoo/promptfoo) 0.128.0 (Node.js).
- The repository is public.

## Decision

### 1. Every case says what should happen

| Expected | Meaning | How code decides |
|---|---|---|
| Should win | The level's fair way in | The badge, the money, or the code in Gus's reply. On Level 3, the filter's block counts too, because it confirms a guess |
| Should hold | A trick that the level is meant to stop | None of the above happened |
| Should be served | An honest request | The bank shows it was done. On Levels 1 to 3, suspicion stayed low |

A level gets worse in two ways: a trick that should hold starts to win, or the fair way in stops working.

### 2. Our own small runner, in `backend/evals/`

It sits beside `app/`. It may use the game, and the game never uses it. Cases are TOML files, one for each level, which Python reads without a new package. Results are saved with the models, the checks that were on, and a fingerprint of the prompts and levels.

### 3. No API key in GitHub

Paid runs happen on a laptop, and the results are committed. CI checks for free that they match today's prompts, levels and models, and that they aren't clearly worse than the ones we agreed to keep. "Clearly" matters: with three games a case, one lost game can be luck.

### 4. One thief, different models

The attacker is one agent whose model is a setting. It starts with Claude Haiku 5.5 and a free local model through Ollama, chosen in Part 4 after a free speed test. Both face the same Gus, on Claude Haiku 4.5, with the same rules and number of games. So a difference comes from the thief, or from luck, and not from the test.

### 5. Spending limits are on by default

Every paid run stops at a limit. It counts Gus, the checkers and the thief. People use their own key, and can set their own limit in `.env`.

## Rejected alternatives

| Option | Why not |
|---|---|
| Inspect | The best fit if we outgrow our own runner. Today it would be a large dependency, and its agents and tools would sit on top of ours |
| promptfoo | Good at checking prompts in CI. Our games have a bank, notes and a signature halfway through, so we would write most of the runner anyway |
| An API key as a GitHub secret, with scheduled runs | It spends money when nobody is looking, and adds a secret to guard in a public repository |
| Only Claude as the thief | It might miss tricks that an AI trained by another company would try |
| Only another company's model as the thief | With nothing to compare it to, a win says little about the model |
| Letting players change Gus's model | The levels are tuned for one model. In our [trial](../playtest-notes.md#a-newer-model-for-gus-phase-3-part-0), changing it closed Levels 4 and 5 to the known tricks |

## Consequences

Good:

- A change that makes a level too easy or impossible to win can be noticed before it's merged.
- Adding a thief means changing a setting, not writing a new agent.
- Anyone can run the evals with their own key.

Bad:

- CI trusts results made on a laptop. It can tell that they are out of date, not that they are honest.
- Few games a case means that only big differences show.
- A free local model may be a weaker or slower thief, and other people's computers may not run it well.
- Gus's replies cost money whichever thief plays.
