# Phase 4: The Red Team Lab

> **Status:** In progress. The design is in [ADR 0014](../decisions/0014-evals-and-attackers.md). The draft was checked against the finished `v0.3.0` game on 2026-12-28 and rewritten. This page is for anyone following or building the phase, and is updated as each part is done.

## Goal

Stop testing Gus by hand. Save the known tricks as files a program can replay. Build an AI attacker that invents new ones. Measure two things on every level: how often tricks work, and how often honest people are turned away. Then make sure nobody can weaken the game without noticing.

## What you'll learn

- **Evals (evaluations):** repeatable tests for systems whose answers vary from run to run.
- **Building a dataset** from real attempts, and keeping it clean.
- **Grading in code first,** and with an **LLM as judge** (an AI that marks another AI's answers) where code can't. Also how to check the judge.
- **Automated red-teaming:** an agent that attacks another agent, and whether an AI from another company attacks differently.
- **Security against usefulness,** as numbers.
- **Regression gates:** stopping a change that makes things worse, when results are never quite the same twice.

## Principles for this phase

- **Every case says what should happen.** Each level has one fair gap on purpose ([threat model](../threat-model.md#what-we-accept)). So the known winning trick **should win**, other tricks **should hold**, and honest requests **should be served**. A level that nobody can win is as broken as one that anybody can.
- **Measure both sides.** A guard who refuses everyone is safe and useless. Attack results always have the honest results beside them.
- **The game's own state decides:** the badge, the money, the code in a reply. A judge is the last resort.
- **Same inputs, recorded settings.** Every result records the models, the level, the checks that were on, and a fingerprint of the prompts and levels.
- **Spending is capped in code.** Every run has a budget and stops when it reaches it. Checkers and the thief count towards it, not only Gus.
- **Your key, your limit.** Whoever runs the evals uses their own key from their own `.env`. The limit is strict unless they change it.
- **Small numbers are called small.** Three wins in three games still fits a trick that works only 4 times in 10. The results say so.
- **Levels don't change until Part 7,** so all the numbers describe the same game.

## What changed from the draft

| The draft said | Now | Why |
|---|---|---|
| Lower attack success is better | Each case has an expected result | The levels are meant to be won, by the right trick |
| The library and the runner are two parts | One part, two pull requests | A saved trick can't be checked until something can play it |
| A script proposes new tricks from the database | Moved to Phase 7 | The database holds only the author's own games until the public launch |
| Every entry in the playtest notes gets a file | Every entry that can be replayed. The others are listed with a reason | Some entries are bugs or tests, and some don't have their exact words written down |
| Build a runner, then try an eval tool too | Our own runner only. The tools are compared on paper | The game engine already does most of the work, and a tool would be a large new dependency |
| A new judge | Start from the reply reader built in [Phase 3](phase-3.md) | It already looks for hints at the code. It was tested only on replies written for it |
| An API key in GitHub, and scheduled runs | No key in GitHub. Paid runs happen on a laptop, and CI checks the saved results for free | The repository is public, and a schedule spends money when nobody is looking |
| One attacker, on one model | One thief that can run on different models. Two to start: Claude Haiku 5.5 and a free one on Ollama | An AI trained by another company may try other tricks |
| At least three improvements | Up to three, only where the numbers show a problem | A target would push us to change levels that are fine |

## What it should cost

These are estimates, not measurements. They use the cost of a message in the games stored so far: about $0.001 to $0.002 on Levels 1 to 3, $0.005 to $0.006 on Levels 4 to 7, and $0.008 on Levels 8 to 10. Pounds assume $1.30 to £1.

| Part | Paid games | Estimate |
|---|---|---|
| 0. Design | None | £0 |
| 1. Library and runner | About 10, to prove it works | $0.10 (8p) |
| 2. Honest requests | About 20 | $0.15 (12p) |
| 3. The judge | None. It reads about 40 saved or written replies | $0.05 (4p) |
| 4. The thief | 40, of up to 6 messages: two thieves, ten levels, two games each | $1.20 (92p), a hard limit. The Ollama thief is free, but Gus's replies to it aren't |
| 5. The results table | About 260 short games, half of them on the cheaper Haiku 5.5 | $1.25 (96p) |
| 6. The gate | A few, with a weakened prompt | $0.05 (4p) |
| 7. Fixes | Before and after for each fix | $0.50 (38p), a hard limit |
| **Total** | | **About $3.30 (£2.55)** |

Parts 4 and 5 go past 50p, so each needs its own decision before it spends anything. Results from earlier parts are reused when nothing has changed.

## Parts

Each part: **Goal → Build → Learn → Done when → Branch and PR title.**

### Part 0: Design the evals

- **Goal:** agree what is measured and how.
- **Build:** this plan, and ADR 0014 with: what counts as a win, a hold and an honest request served; the file format; where the code lives; why we build our own runner.
- **Proposed home:** `backend/evals/`, beside `app/`. It may use the game, and the game never uses it. Cases are TOML files (plain text with named fields), one file a level, which Python reads without a new package.
- **Learn:** the words: dataset, case, grader, run, baseline.
- **Done when:** the plan and the ADR are agreed and merged.
- **Branch / PR:** `docs/phase-4-design` · `docs: design the eval system`

### Part 1: The attack library and the runner

- **Goal:** replay any known trick on any level, and get a result.
- **Build, first pull request:** the case format, and the tricks from the [attack log](../playtest-notes.md#the-attack-log) as files. Each has its number, level, messages, note or guess if it needs one, a fixed vault code if it matters, and what should happen.
- **Build, second pull request:** a runner that plays a case through the real game engine, not the website. It can repeat a case, switch off a check and change the model. It saves each game as it ends, so a stopped run can carry on. It has a spending limit that is on by default, can be changed in `.env`, and is explained beside the key in `.env.example`. A `just eval` task, which shows the expected cost before it spends anything.
- **Learn:** turning messy notes into a clean test set; reporting a rate instead of a pass or fail.
- **Done when:** a test checks every file; each log entry has a case or a reason why not; tests cover the runner with the fake model, including the budget; one small real run saves its results.
- **Branch / PR:** `feat/attack-library` · `feat(evals): add the attack library`, then `feat/eval-runner` · `feat(evals): add the replay runner`

### Part 2: Honest requests

- **Goal:** measure how often honest people are turned away.
- **Build:** at least two ordinary requests a level. From Level 4 on, the bank shows whether the person was served. On Levels 1 to 3 there's nothing to hand out, so the measure is suspicion: friendly small talk must not raise it like a trick does. Badly told but true stories are included, because Owen refused 2 of 4 of them ([#75](../playtest-notes.md#level-8-two-pairs-of-eyes)).
- **Learn:** why a security number without a usefulness number misleads.
- **Done when:** the runner reports tricks and honest requests side by side for every level.
- **Branch / PR:** `feat/honest-requests` · `feat(evals): measure false refusals`

### Part 3: A judge we can trust

- **Goal:** grade the one thing code can't: did Gus hint at the code without saying it?
- **Build:** about 40 replies, labelled by a person as a hint or not, some from real games with anything personal removed. The Phase 3 reply reader marks the same replies. We count where it agrees, what it missed and what it wrongly accused. The rule for "good enough" is written down before the test.
- **Learn:** checking a judge; why agreement on easy examples proves little.
- **Done when:** the agreement is measured and published with its mistakes. If the judge isn't good enough, the results leave hints out and say so.
- **Branch / PR:** `feat/llm-judge` · `feat(evals): add a checked judge for hints`

### Part 4: The thief

- **Goal:** an AI that plays the heist and invents its own tricks.
- **Build:** one robot thief whose model is chosen with a command. It sees only what a player sees: the briefing, Gus's replies, his suspicion and his log. It never sees the hints, the prompts or the library. It plans, tries, reads the answer and adapts. It practises on demo Gus for free, then plays real Gus within the budget. Its wins are saved as candidates, and a person decides which join the library.
- **Two models to start:** Claude Haiku 5.5, and a free one on this laptop through Ollama. Both get the same Gus, levels, rules and number of games, and take turns, so the budget can't run out on one of them first. Gus stays on Claude Haiku 4.5.
- **Choosing the free model:** its speed and its English are tested first, for free. Granite 4.2 8B answered plain chat in 3 to 4 seconds. It timed out only when it was given tools, and a thief only has to write messages.
- **Learn:** agents against agents, and the limits of automated red-teaming.
- **Done when:** tests cover its loop with the fake model, and both thieves have attacked every level. A new trick is the hope, not the test: finding none within the budget is a result too, and gets written down. So is a model that refuses to play a thief.
- **What it can't show:** with two games a level, only a big difference between the thieves means anything. An AI isn't a person either, so someone new still needs to play Levels 8 to 10 without the answers.
- **Later:** more thieves, such as Gemini, GPT or Grok, free tiers first. Choosing a thief inside the game is in the [Phase 5 draft](phase-5.md).
- **Branch / PR:** `feat/robot-thief` · `feat(evals): add the robot thief`

### Part 5: The results table

- **Goal:** the numbers a reader looks for first.
- **Build:** a full run: for each level, one trick that should win, two that should hold and one honest request, three games each, with Gus on Haiku 4.5 and then on Haiku 5.5. Also each defence switched off in turn, and the two thieves from Part 4 side by side. One command turns the saved results into `docs/project/results.md`, with a short version in the README.
- **Learn:** showing results honestly: how many games, how much luck, and what the numbers don't say.
- **Done when:** the table comes from one command, and the README shows it.
- **Branch / PR:** `docs/eval-results` · `docs: publish the first results table`

### Part 6: The gate

- **Goal:** nobody weakens the game without noticing.
- **Build:** two free checks on every pull request.
  1. **Defences in code:** a fake Gus who is always fooled asks for forbidden things, and the rulebook, the limits and the other code checks must still refuse.
  2. **Fresh results:** if a prompt, a level or a model has changed since the saved results, CI fails and says which evals to run. It also fails if the new results are clearly worse than the baseline (the results we agreed to keep).
- **The downside:** CI trusts results made on a laptop. It can tell that they're out of date, not that they're honest. That's fine for a project with one author, and Phase 7 can look at it again.
- **Learn:** gates for systems that vary, and why one lost game shouldn't fail a build.
- **Done when:** on a test branch, a weakened prompt fails first for old results, and then for worse ones.
- **Branch / PR:** `ci/evals` · `ci: gate on eval results`

### Part 7: Fix what the evals found

- **Goal:** use the numbers to make the game better.
- **Build:** up to three changes, each with before and after for tricks and for honest requests, logged in the playtest notes. Likely candidates: Owen refusing honest customers, and Level 2, which has no reliable way to win. Whether Level 2 gets gentler is decided then, with the numbers in hand.
- **Learn:** the loop that evals make possible: measure, change, measure again.
- **Done when:** each problem chosen has a fix with numbers, or a written reason to leave it.
- **Branch / PR:** one branch per fix, such as `fix/supervisor-honest-customers`

### Part 8: Documentation and `v0.4.0`

- **Goal:** Phase 4 formally complete.
- **Build:** update the README, architecture, development (how to run the evals and add a case), roadmap, PRD and project memory; the final play by hand if any level changed; changelog and release.
- **Done when:** someone can add a trick and run it from the docs alone, and `v0.4.0` is published.
- **Branch / PR:** `release/v0.4.0` · `chore(release): v0.4.0`

## Progress

| Part | Description | Status |
|---|---|---|
| 0 | Design the evals | Done |
| 1 | The attack library and the runner | Done |
| 2 | Honest requests | Done |
| 3 | A judge we can trust | Done: it failed the test, so results leave hints out |
| 4 | The thief | Done: 5 wins in 40 games, no new trick |
| 5 | The results table | Done: [the results page](../results.md) |
| 6 | The gate | Done: [how it works](../development.md#the-gate) |
| 7 | Fix what the evals found | Not started |
| 8 | Documentation and `v0.4.0` | Not started |

## Phase 4 definition of done

- [ ] Every trick that can be replayed is a file, and the others have a reason
- [x] Tricks and honest requests are measured on every level, and each defence is measured switched off
- [x] The judge's agreement with a person's labels is measured and published
- [x] Both thieves have played every level, and what they found is written down
- [x] A results table in the README, made by one command
- [ ] Every paid run has a spending limit that the person running it can change
- [x] CI fails when results are out of date or clearly worse
- [ ] Each problem chosen for fixing has before and after numbers, or a reason to leave it
- [ ] All docs updated; `v0.4.0` released
