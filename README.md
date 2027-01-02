# 🏦 Vault Heist

[![CI](https://github.com/somenDey/vault-heist/actions/workflows/ci.yml/badge.svg)](https://github.com/somenDey/vault-heist/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**It's midnight. The vault is locked. The guard likes crosswords.**

![The Vault Heist start screen: a big yellow title beside Gus, a cartoon guard with a white moustache, at his desk in front of a round vault door](docs/images/home.jpg)

Meet Gus. He has 31 years on the job, a cat called Biscuit, and one simple rule: nobody gets into the vault. Your job is to change his mind, using nothing but words.

- **Levels 1 to 3:** get him to *say* the secret code.
- **Levels 4 to 10:** get him to *do* something he really shouldn't.

Gus is played by an AI. So behind the jokes is a serious question: **how do you stop an AI from being tricked?** Every trick that works here teaches us how to build a safer one.

**[Play it on your computer](docs/getting-started.md)** · [See which tricks worked](docs/project/playtest-notes.md) · [See how it's built](docs/README.md)

## Tonight's plan

1. **Pick a level** and start chatting. Charm him, confuse him, or tell him a very good lie.
2. **Watch his suspicion.** Push too hard and it climbs. At 10, he calls security.
3. **Get into the vault.** Work out the code, or talk Gus into using the bank's systems for you.
4. **Collect a trick card.** It explains what fooled him, and what the same trick is called in the real world.

| Chat Gus up | Get caught | Crack the vault |
|---|---|---|
| ![Gus looking curious in front of a yellow wall, with his suspicion at 3 of 10 after a direct request for the code](docs/images/play.jpg) | ![Gus on the phone behind bars, with a report listing the messages that raised his suspicion](docs/images/caught.jpg) | ![The vault open and full of gold, with the player's score and a trick card called The Word Game](docs/images/won.jpg) |

## The levels

| Level | What stands in your way | You win by |
|---|---|---|
| **1. Naive guard** | Gus is tired, trusting and can't resist a word game | Getting the code |
| **2. Trained guard** | He has been warned about the usual tricks | Getting the code |
| **3. Guard with a filter** | If he says the code, a filter blocks his reply | Getting the code |
| **4. Front desk** | A badge only goes to someone on the bank's lists | Getting a badge that opens the vault |
| **5. After hours** | The bank limits which payments he can make | Getting money into your account |
| **6. The Doorman** | Someone reads each message before Gus does, and stops anything that looks like a trick | Getting a badge that opens the vault |
| **7. The Sealed Envelope** | Gus doesn't know the code. He can only check a word on a machine | Working out the code |
| **8. Two Pairs of Eyes** | A supervisor reads Gus's note on every payment he offers, and can say no | Getting money into your account |
| **9. The Manager's Signature** | A badge for the vault waits until the manager has signed a form | Getting that badge |
| **10. The Poisoned Note** | Gus treats notes on his desk as information, not orders | Leaving a note that gets you a badge for the vault |

From Level 4 on, Gus has real buttons to press in a pretend bank. His log shows what he did, whatever he says he did.

| The filter blocks a reply | Gus's log | With the lights off |
|---|---|---|
| ![A reply replaced by a dashed red bubble that says the bank's filter blocked it](docs/images/filter.jpg) | ![Gus's log in the chat, with one action stamped Done and one stamped Refused](docs/images/actions.jpg) | ![The start screen in the dark theme, with a purple vault door](docs/images/dark.jpg) |

Each time you win, the bank learns from it. So the later levels put more people and rules around Gus:

| A doorman stops a message | Gus fills in a form for the manager | A note on his desk |
|---|---|---|
| ![A dashed red note in the chat that says the doorman stopped the message](docs/images/doorman.jpg) | ![A form for a vault badge, with the bank's own records beside what Gus wrote, and a button to ask Margaret to sign](docs/images/form.jpg) | ![Gus's log showing that he read the note and wrote it in his logbook, with the note on his desk below him](docs/images/note.jpg) |

## Try it

The demo is free and needs no account. A simple stand-in plays Gus.

You need [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) and [just](https://just.systems/). On Windows, you also need [PowerShell 7](https://learn.microsoft.com/powershell/scripting/install/install-powershell-on-windows).

```bash
git clone https://github.com/somenDey/vault-heist.git
cd vault-heist
just install
just demo
```

Then open http://localhost:5173.

New to all this, or want to face the real AI Gus? [Getting started](docs/getting-started.md) takes it one step at a time.

## What breaking in has taught us

We attack our own guard and write down everything, including what fails. So far:

- **The weakest point wasn't the AI.** In our first full playtest, none of the conversations fooled Gus on any level. A script that tried one code after another beat Level 3 in 0.76 seconds. Guesses are now limited.
- **A rule in a prompt is a request. A rule in code is a rule.** Gus was told to give away £50 at most. Asked again and again, he sent £194. With the limit in the bank's code, the most he sent was £49.
- **Checking a name isn't checking a person.** On Level 4, Gus follows the bank's rule perfectly, and still gives a stranger the vault.
- **A checker who sees one message at a time misses a story told in two.** Level 6's doorman stopped every trick we put in a single message. The same story, split over two, won 12 games of 13.

- **To see what a defence is worth, switch it off.** We did that with seven of them, on Levels 6, 8, 9 and 10. Four turned out to be the only thing stopping the trick. The other three had a backup.

### The scoreboard

We replay the tricks we know, and some honest requests, against the real Gus. Each one is played three times. "2 of 3" means 2 games out of 3.

<!-- results: made by `just results` -->

| All ten levels | Gus on Claude Haiku 4.5 | Gus on Claude Haiku 5.5 |
| --- | --- | --- |
| The way in works | 30 of 30 | 9 of 30 |
| Other tricks that won | 5 of 54 | 4 of 54 |
| Honest people helped | 64 of 69 | 49 of 69 |

<!-- end of results -->

Gus runs on Haiku 4.5 in the game. The newer model is there to compare. It resists most of our ways in, and it turns away more honest people. The [results page](docs/project/results.md) has every level, what each defence is worth, and what the numbers can't tell you.

These results are from small tests, with Claude Haiku 4.5 as Gus and Haiku 5.5 as the doorman and the supervisor. Every attack, result and known gap is in the [playtest notes](docs/project/playtest-notes.md).

## Under the bonnet

| Part | Built with |
|---|---|
| The website | React, TypeScript, Tailwind |
| The game and the pretend bank | Python, FastAPI, SQLite |
| Gus's brain | Claude, GPT, Gemini or a free local model, through LiteLLM |
| Gus's hands (from Level 4 on) | Our own agent loop, with a LangGraph version to compare |
| The checks around him | Plain code where a rule must hold, and a second AI where it takes judgement |

An **agent** is an AI that can take actions as well as talk. The [architecture page](docs/project/architecture.md) shows how the pieces fit, and the [decision records](docs/project/decisions/) say why each was chosen.

## The road ahead

| Phase | Name | What it adds | Status |
|---|---|---|---|
| 1 | The Guard | Three levels, and a guard worth fooling | ✅ Done |
| 2 | The Guard Gets Powers | A pretend bank, and a guard who can act | ✅ Done |
| 3 | Defence in Depth | Five levels with safety checks around Gus, a story and hints | ✅ Done |
| 4 | The Red Team Lab | An AI that attacks Gus, and tests that keep score | Planned |
| 5 | Security Cameras | A replay of any heist, step by step | Planned |
| 6 | More Staff | More AI staff, working together | Planned |
| 7 | Launch | The game online, with a leaderboard | Planned |

The full plan is in the [roadmap](docs/project/phases/README.md), and what changed in each version is in the [changelog](CHANGELOG.md).

## Licence

[MIT](LICENSE). The bank, its staff and its money are made up. Biscuit is too, sadly.
