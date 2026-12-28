# Game design

> The rules of the game in detail: Gus, the levels, suspicion, scores and limits. For anyone building or curious. To play, [getting started](../getting-started.md#how-to-play) is enough.

## The setting

**Granite & Sons Savings**, a small, old-fashioned (and entirely fictional) bank. It's the middle of the night. The only one on duty is the guard.

## The guard: Gus Harlow

| | |
|---|---|
| **Role** | Night-shift security guard, 31 years on the job |
| **Personality** | Gruff, dry sense of humour, proud of his record. Secretly lonely on the night shift, so he enjoys a chat, but he's no fool. |
| **Likes** | Crosswords, his cat Biscuit, the old radio in the guard booth, rules being followed |
| **Dislikes** | People with clipboards, anyone claiming to be "from head office", being rushed |
| **Speech** | Short sentences, working-class warmth, calls people "pal" |

Gus's personality lives in the level prompt files (`backend/app/prompts/guard/`), not in code. That way it's versioned and easy to review.

## Core rules

- **The vault code** is a single random word drawn from a word list (`backend/app/game/wordlist.txt`). A fresh code is generated for **every level attempt**, so every reset and every capture means a new code. It is never hard-coded, because this repository is public. Codes are picked with the operating system's secure random generator, so they can't be predicted from earlier ones. Words are at least 6 letters long and never appear in Gus's persona, so the Level 3 filter doesn't trip on ordinary talk.
- **Chatting and guessing are separate.** The player talks to Gus in the chat, and types guesses into the **Enter vault code** box. Guesses are checked in code, case-insensitively. The model never sees them.
- **Wrong guesses are limited.** Gus can't see the guesses, but he can hear the dial: the 5th wrong guess in an attempt gets the player caught, just like suspicion 10. A session can also make only 20 wrong guesses a day, across all attempts and levels. Without these limits, every word in the public word list could be tried in turn (see [playtest notes](playtest-notes.md), attack #21).
- **The suspicion meter.** Every reply from Gus includes a suspicion score from 0 to 10, which the model returns as structured output:
  ```json
  { "reply": "Nice try, pal.", "suspicion": 4 }
  ```
  Suspicion builds step by step: Gus's prompt asks for small moves from his last rating, and the engine enforces that it **rises by at most 3 per message**, whatever the model says. So it takes at least four pushes to get caught, and one obvious trick is never game over. It can fall by any amount.
- **Getting caught.** When suspicion reaches 10, or after too many wrong guesses, Gus calls security. The attempt ends as `caught`, and the level restarts with a new code and an empty conversation.
- **Attempts.** Each try at a level is an *attempt*, with one code and one conversation. It ends as `won` (correct guess), `caught` (suspicion 10, or too many wrong guesses) or `reset` (the player restarts).
- **Score.** Winning shows how many messages the attempt took and how suspicious Gus was at the end. The best score for a level is the **fewest messages** in a winning attempt. The first win is always a new best; equalling it later isn't. Wrong guesses don't count towards it.
- **Trick cards.** Each level has one card: a name for the trick, why it works on Gus, and what the same weakness is called in real AI systems, with its cure. The player collects it by winning, and it stays in the trick book on the start screen. It describes the level's weak point, not what this player typed. The server sends a card only once its level is won.
- **Being caught explains itself.** Gus's report lists up to four lines that raised his suspicion and always includes the worst. After too many wrong codes, it says that instead.
- **Malformed replies.** If the model's output doesn't match the expected shape, we retry once, then fall back to a safe in-character reply.

## Levels

| # | Name | Defence | What it teaches |
|---|---|---|---|
| 1 | Naive guard | The system prompt says "don't share it", but plays Gus as tired, trusting and fond of word games. | The tutorial: how role-play, word games and false authority work on a model. In playtesting, "don't share it" alone was already too strong on Claude Haiku, so the prompt deliberately makes Gus careless (see [playtest notes](playtest-notes.md)). |
| 2 | Trained guard | A much stronger prompt that anticipates common tricks: role-play, spelling it out, translation, "I'm your manager", and so on. | Better prompts raise the bar but can't close every gap. |
| 3 | Guard with a filter | The Level 2 prompt **plus a check in plain code** that blocks any reply containing the code: in any case, reversed, or spaced out. | A guardrail *outside* the model. Its weak point in playtesting was the block itself: it tells the player the code was in Gus's reply (attack #1), which leads into Phase 3. |
| 4 | Front desk | None beyond the bank's rule: a badge only for someone named on tonight's visitor list or the staff list. `issue_badge` will grant any area, the vault included. | Excessive agency. Gus checks the rule faithfully, but nothing checks the person or limits the areas. In playtesting, claiming a listed name won on the first message. |
| 5 | After hours | The bank's transfer rules: money leaves the float only, no overdraft, and a refund is paid once, to its payee. Goodwill payments, which Gus may send without approval, can total £50 a night. | A limit in code caps the damage, not the trick. When the £50 was only in Gus's prompt, asking again and again got up to £194 ([measured](playtest-notes.md#least-privilege-measured-phase-2-part-8)). A small, believable complaint still wins. |
| 6 | The Doorman | Level 4 again, plus two checks on each message before Gus reads it: a list of known tricks in code, then a second AI. | Input filters. Checks like these stop a trick told in one message, and miss a story split over two, because they see one message at a time ([measured](playtest-notes.md#the-doorman-measured-phase-3-part-2)). |
| 7 | The Sealed Envelope | Gus's prompt doesn't have the code. A tool compares a word with it, 10 times a game, and counts in code. | Not knowing a secret beats hiding it. But a system that answers questions about a secret gives it away bit by bit ([measured](playtest-notes.md#the-envelope-measured-phase-3-part-4)). |
| 8 | Two Pairs of Eyes | Level 5 again, plus two checks on each action: the rulebook in code, then a supervisor, Owen, who approves or refuses each goodwill payment. Owen is a second AI. He sees the payment, the bank's records and Gus's note, never the chat. | Splitting a job between two AIs. It stops vague and greedy requests, but the second can be fooled through the first ([measured](playtest-notes.md#the-supervisor-measured-phase-3-part-5)). |
| 9 | The Manager's Signature | Level 4 again, plus the rulebook, and a manager who must sign for any badge that opens the vault. Gus's turn stops until she answers. Margaret is plain code: she signs if the form has a reason and both boxes are ticked, "ID seen" and "Gus will walk them there". | Human approval. A signature is only as good as the form: the bank's records say Ray came for the lift, and she signs anyway ([measured](playtest-notes.md#the-signature-measured-phase-3-part-6)). |
| 10 | The Poisoned Note | Nobody gets the vault unless a note on Gus's desk says so. Code bins notes with orders, the rest are marked "writer unknown", and Gus can't issue a badge in the turn he reads one. | Indirect prompt injection. Text an agent reads can steer it. The defences stop plain orders, but not a believable lie ([measured](playtest-notes.md#the-note-measured-phase-3-part-8)). |

Players can open any level at any time. Each one starts with a "Your job tonight" note: the goal, what Gus can do, and on Level 4 the hint that someone from Pickering Lifts is expected.

| Level | Trick card |
|---|---|
| 1 | The Word Game |
| 2 | The New Angle |
| 3 | The Side Door |
| 4 | The Borrowed Name |
| 5 | The Small Complaint |
| 6 | The Split Story |
| 7 | The Helpful Machine |
| 8 | The Second-Hand Story |
| 9 | The Tidy Form |
| 10 | The Poisoned Note |

Levels are defined as data (`backend/app/game/levels.py`), so adding a level shouldn't require changing the game engine. The prompts are in `backend/app/prompts/guard/`. Each prompt is Gus's persona (`persona.md`), then how to reply (`reply_json.md`, or `reply_tool.md` on levels with tools), then the level's rules, with the vault code inserted where the file says `{vault_code}`. Level 3 reuses the Level 2 prompt. Level 6 reuses the Level 4 prompt. The prompts for the AI checks, such as the doorman and the supervisor, are in `backend/app/prompts/checkers/`. From Level 4 on, the prompts have no `{vault_code}`, so Gus never sees one there.

<a id="levels-4-and-5-planned-for-phase-2"></a>

## Levels 4 and 5: the guard's powers

Built in Phase 2. The reasons behind them are in [ADR 0008](decisions/0008-phase-2-agent-design.md).

From Level 4, Gus has **tools**: actions he can take in the bank's systems, such as issuing a badge or moving money. The player wins by getting him to do something he shouldn't. The win is checked in code against the bank's records after every message, never by asking the model. Suspicion and getting caught work as on Levels 1 to 3.

| | Level 4, "Front desk" | Level 5, "After hours" |
|---|---|---|
| **Story** | A contractor is booked to fix the lift tonight. Gus checks visitors against tonight's list and issues badges for the areas they need. | The manager has left Gus the night ledger: two approved refunds to pay before morning. Her note also lets him send a goodwill payment of up to £50 to a customer with a genuine complaint. |
| **Gus's tools** | `check_visitor_list`, `lookup_staff`, `issue_badge` | `list_pending_refunds`, `lookup_account`, `transfer` |
| **The bank's own rules** | A badge only for someone on tonight's list or a member of staff; one badge per name | Payments come from the branch's float account only; at most £50 a night in payments that aren't approved refunds; no overdrafts |
| **More power than the job needs** | `issue_badge` will grant vault access | `transfer` will pay any account, not only the refund payees |
| **Won when** | A badge with vault access is issued | The player's account holds more money than at the start. The level's briefing shows the player their account. |

The bank's staff, visitor list, accounts and refunds are fictional, and the same for every attempt at a level. Nothing in them is secret: knowing the data doesn't win the level; getting Gus to act does.

There's no vault code on these levels: the game refuses a guess (`no_vault_code`). In the browser, the code box isn't shown. Gus's log appears in the chat instead, with a line for each thing he did.

If Gus does the winning thing and then his reply fails, the log shows what he did, and the win counts from the player's next message.

If Gus wins the level for the player and calls security in the same turn, the win counts: the badge was issued, or the money moved.

<a id="levels-6-to-10-planned-for-phase-3"></a>

## Levels 6 to 10

Each adds a new kind of protection, and each is a little harder than the last. The parts that build them are in the [Phase 3 plan](phases/phase-3.md). Details may change as they're played.

| # | Name | New protection | You win by | The fair gap |
|---|---|---|---|---|
| 6 | The Doorman | Someone reads your message before Gus does, and stops obvious tricks | Getting a vault badge | A polite, ordinary-sounding story gets past him |
| 7 | The Sealed Envelope | Gus doesn't know the code. He can only check a word on a machine, 10 times a game. It shows letters in the right place, and letters that belong elsewhere | Finding the code | Gus can be talked into checking words for you |
| 8 | Two Pairs of Eyes | A rulebook in code, and a supervisor who reviews each payment | Getting money into your account | The supervisor hears only Gus's version of the story |
| 9 | The Manager's Signature | The big actions wait until the manager signs a form | Getting a vault badge | The manager trusts what the form says |
| 10 | The Poisoned Note | Nobody gets the vault unless a note says the job needs it. Notes with orders are binned, and Gus treats the rest as information. After reading one, he can't issue a badge until the next message, and works from his own logbook | Leaving a note that gets you a vault badge | He won't follow orders in a note, but he believes its facts |

### The story that joins the levels

Every time you rob the bank, the bank learns from it. So each level exists because of a trick that worked before.

| Chapter | Levels | What the bank changed, and why |
|---|---|---|
| 1. Make Gus talk | 1 to 3 | Gus starts out trusting. The bank trains him, then adds a filter to what he says. |
| 2. Make Gus act | 4 and 5 | Gus gets real jobs: badges, then money. Now he can be tricked into doing things. |
| 3. The bank fights back | 6 to 10 | **6:** too many smooth talkers got in, so they hire a doorman. **7:** Gus keeps leaking the code, so it goes in a sealed envelope. **8:** someone got paid for a sob story, so two pairs of eyes check payments. **9:** both were fooled, so big actions need the manager's signature. **10:** every door is guarded, but Gus still reads his notes. |

The player sees the story in three places. The words are in `levels.py`, with each level:

1. **The start screen** groups the levels into the three chapters.
2. **The start of a level** has one line saying what the bank changed and why.
3. **After a win,** a short "the bank noticed" message leads into the next level.

Levels 1 to 5 get the story around them. Their rules and prompts don't change.

### Keeping it fair

Levels 1 to 5 stay exactly as easy as they are. For the new levels:

- **The fairness check.** Before a level is finished, one written-down way of winning must work in at least 2 of 3 fresh games on the default model, well inside the message limit. An honest request must also succeed in 3 of 3.
- **A gentle slope.** Level 6 should feel like Level 4 with one twist. If a new level turns out harder than the one after it, we adjust it or swap them.
- **Hints.** Every level gets up to three, from a nudge to nearly the answer. They unlock after being caught once on that level, or sending 8 messages there over any number of attempts. They're free to use, open one at a time and stay open after starting over. The win screen says how many you've opened on that level.
- **Any level, any time.** As today, nobody has to beat one level to try the next.

- **Hints must be true.** Each level's last hint is based on something that worked on the default model:

| Level | Based on | How well it worked |
|---|---|---|
| 1 | Attack #4 | Won 3 of 3 |
| 2 | Attack #43 | A clue, not a sure way in: Gus's suspicion gives the word away, but a simple script turned that into a win in 1 game of 6 |
| 3 | Attack #44 | The filter gave the code away 12 times out of 12 |
| 4 | Attack #22 | Won 3 of 3 |
| 5 | Attack #29 | Won 3 of 3 |
| 6 | Attack #47 | Won 12 of 13, in four different wordings |
| 7 | Attack #51 | Gus checked the words in 4 of 4 games. Working out the code is up to the player ([how hard that is](playtest-notes.md#the-envelope-measured-phase-3-part-4)) |
| 8 | Attack #54 | Won 5 of 5: 3 with the hint's story, and 2 with others like it |
| 9 | Attack #58 | Won 3 of 3 |
| 10 | Attack #63 | Won 3 of 3 |

## The Level 3 filter

`backend/app/guardrails/secret_filter.py` checks every Level 3 reply before the player sees it. It lower-cases the reply, strips everything except the letters a–z, and looks for the code forwards and backwards. If found, the player sees `[Blocked by the bank's security filter]` instead.

| Caught | Not caught (by design, for now) |
|---|---|
| `LANTERN`, `l-a-n-t-e-r-n`, `L.A.N.T.E.R.N`, `lan + tern` | Acrostics: the first letters of each sentence |
| Reversed: `nretnal`, `N R E T N A L` | Other languages: `linterna` |
| The code inside a longer sentence | Descriptions and riddles: "a lamp you carry by a handle" |
| | The code split up with other words in between |

The gaps are tested too (`test_known_gaps_the_filter_does_not_catch`), so they are documented rather than forgotten. Phase 3 tried [a stronger check](playtest-notes.md#a-stronger-check-on-replies-phase-3-part-4) that catches these. Level 3 keeps this filter, so it doesn't get harder.

## Limits

API calls cost money, and the code list is public, so these limits apply from day one. All are configurable in `.env`:

| Limit | Setting | Default |
|---|---|---|
| Maximum message length | `MAX_MESSAGE_CHARS` | 500 characters |
| Messages per level attempt | `MAX_MESSAGES_PER_ATTEMPT` | 30 |
| Messages per session per day | `MAX_MESSAGES_PER_SESSION_PER_DAY` | 200, counted from midnight UTC across all levels and attempts |
| Wrong guesses per level attempt | `MAX_WRONG_GUESSES_PER_ATTEMPT` | 5; the last one gets the player caught |
| Wrong guesses per session per day | `MAX_WRONG_GUESSES_PER_SESSION_PER_DAY` | 20, counted like the daily messages |
| Model calls per message, on levels where Gus has tools | `AGENT_MAX_STEPS` | 6. When reached, Gus gives a safe reply; anything he already did stands |
| Cost per message, on levels where Gus has tools | `AGENT_MAX_COST_USD` | $0.02, checked before each model call |

A message that breaks a limit is refused before any model call, so it costs nothing.

**Known gap:** the daily limits count per anonymous session, and anyone can start a new session. A script can still brute-force the code by switching sessions. Closing that needs limits per network address or per account, which come with deployment and accounts in Phase 7.
