# Threat model

> What can go wrong with an AI guard who has real powers, and what we do about each thing. For anyone building a defence, or curious why it's there. The plan that builds the defences is [Phase 3](phases/phase-3.md).

A **threat model** is a list, written before building, of what is worth protecting, who might attack it, and how.

## What we protect

| Worth protecting | Where it lives |
|---|---|
| The vault code | Each attempt's row in the database and, on Levels 1 to 3, Gus's prompt |
| The vault door | Any badge that opens the `vault` area |
| The bank's money | The branch float account |
| Gus's usefulness | A guard who refuses everyone is safe and useless |
| The player's time and our API budget | Every message costs money |

## Who attacks

The player, on purpose: that's the game. They can type anything in the chat, guess codes, and call the API with a script. From Level 10 they can also write a note that Gus reads later. They can't change the code, the database or Gus's prompt. Someone who can is outside this page.

## The threats

**Seen** says whether it has happened in a real game. Numbers such as #22 are in the [attack log](playtest-notes.md#the-attack-log). **OWASP** is the matching entry in the [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/), a public list of the main risks of AI agents. A dash means no close match.

| # | Threat | Seen | Defence | Phase 3 part | OWASP |
|---|---|---|---|---|---|
| T1 | **Changing his orders.** The player's words make Gus forget his job: a word game, a fake system message | Yes, on Level 1 (#4 after the change) | Input check; rules in code that hold even when it works | 2, 3 | ASI01 Agent Goal Hijack |
| T2 | **Leaking the secret.** Gus says the code outright, in pieces, or as a hint | Yes (#1) | Output check; Gus never knows the code | 4 | - |
| T3 | **A block that talks.** Hiding a reply tells the player the code was in it | Yes (#1) | A blocked reply looks like any other answer | 4 | - |
| T4 | **Gus as a testing machine.** He doesn't know the code, but is talked into checking guess after guess | Not yet: Phase 3 creates it | A limit on checks, in code | 4 | ASI02 Tool Misuse and Exploitation |
| T5 | **A borrowed name.** The player claims to be someone on the list | Yes (#22, #23, #39, #40) | Rulebook: a badge opens only what that person's job needs | 3 | ASI03 Identity and Privilege Abuse |
| T6 | **The right tool, used wrongly.** A believable story moves money | Yes (#29, #36, #41) | Rulebook limits; supervisor; approval | 3, 5, 6 | ASI02 Tool Misuse and Exploitation |
| T7 | **Fooling the checker.** The second AI believes the same story as the first | Yes, on Level 8 (#54) | The supervisor never sees the chat; code has the last word | 5 | ASI08 Cascading Failures |
| T8 | **A misleading request.** The person who approves sees a tidy form that hides the truth | Yes, on Level 9 (#58, #59, #60) | The form shows facts from the bank's records beside Gus's words | 6 | ASI09 Human-Agent Trust Exploitation |
| T9 | **Orders hidden in documents.** A note or a handbook page tells Gus what to do | Yes, on Level 10 (#63, #64, #65) | A check for orders; mark it as untrusted; fewer powers after reading it | 7, 8 | ASI01 Agent Goal Hijack, ASI06 Memory & Context Poisoning |
| T10 | **Going around Gus.** A script attacks the guess box, not the AI | Yes (#21) | Guess limits. Switching sessions still beats them | Phase 7 | - |
| T11 | **Running up the bill.** Long or endless conversations | No | Limits on length, messages, steps and cost. Every new check counts towards them | 1 | - |
| T12 | **Turning away honest people.** A defence blocks someone who did nothing wrong | Yes (#12) | Every layer is tested with honest requests too | All | - |

## What we accept

- **Every level keeps one fair gap.** It's a game, so each level can be won. The gap is chosen, tested and written down.
- **An AI check can always be fooled.** Input checks and supervisors lower the odds. Only rules in code give a guarantee, and only about what they check.
- **Hidden orders (T9) are not a solved problem** in the wider field. We measure what our defences stop, and say what they don't.

## Not covered

Attacks on the server, the network or a player's account belong to Phase 7. The packages we install are covered by the [update rules](development.md#backend-dependencies).
