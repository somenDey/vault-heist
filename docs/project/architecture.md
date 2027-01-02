# Architecture

> How Vault Heist's pieces connect, as built at the end of Phase 3. For engineers and curious readers. The thinking behind the agent and the bank is in [ADR 0008](decisions/0008-phase-2-agent-design.md), and behind the checks in [ADR 0011](decisions/0011-defence-layers.md).

## The big picture

```mermaid
flowchart LR
    Player([Player]) --> UI["Frontend<br/>React + TypeScript"]
    UI -- "HTTP / JSON" --> API["API routes<br/>FastAPI (thin)"]
    API --> Engine["Game engine<br/>levels, codes, suspicion, limits"]
    Engine --> Checks["Checks around Gus<br/>(Levels 3, 6, 8, 9 and 10)"]
    Checks -- "doorman, supervisor" --> LLM
    Engine --> Agent["Agent runtime<br/>steps, limits, tools"]
    Agent --> Bank["Pretend bank<br/>(from Level 4 on)"]
    Agent --> LLM["LLMClient<br/>our interface"]
    LLM --> LiteLLM["LiteLLM"]
    LiteLLM --> Providers[("Claude · GPT · Gemini · Ollama")]
    Engine --> Repo["Repositories"]
    Repo --> DB[("SQLite")]
    Bank --> DB
```

## How a player moves through the game

```mermaid
flowchart TD
    Home["Start screen ( / )<br/>title, Gus, level cards in chapters, trick book"] -- "Start level 1 / Continue / a level card" --> Play["Level screen ( /levels/N )<br/>Gus at his desk, suspicion, chat,<br/>vault code box or Gus's log"]
    Play -- "Send a message" --> Reply["Gus replies<br/>his face, the wall and the meter change"]
    Reply --> Play
    Reply -- "Suspicion reaches 10" --> Caught["Caught screen<br/>which lines gave you away"]
    Play -- "Wrong code (1st to 4th)" --> Play
    Play -- "5th wrong code" --> Caught
    Play -- "Correct code" --> Won["Win screen<br/>score, trick card, what the bank does next"]
    Caught -- "Try again with a new code" --> Play
    Won -- "Play level N" --> Play
    Won -- "All levels" --> Home
    Caught -- "All levels" --> Home
    Play -- "Back button" --> Home
```

| Screen or action | What the player sees | What happens behind it |
|---|---|---|
| **Start screen** (`/`) | The title and Gus at his desk, a "Start level 1" button (or "Continue with level N"), ten level cards, grouped into chapters and showing which are cracked, and the trick book: one card for each level won, with the player's best score | `GET /api/levels`. An anonymous session is created on the first visit and kept in the browser |
| **Open a level** (`/levels/N`) | Gus at his desk, his mood and suspicion, the chat, the vault code box (Levels 1 to 3, and 7), and how many messages are left. "Your job tonight", with what the bank changed for this level, sits at the top of the chat and folds up after the first message. Until the first message, suggested lines can be sent with one press | `GET /api/levels/N` brings back any conversation in progress, so a reload resumes the game |
| **Send a message** | The message appears straight away and Gus thinks. Then come what he did (from Level 4 on) and his reply, typed out. His face, the wall behind him and the meter follow his suspicion, and "+3" shows how far it rose | `POST /api/levels/N/chat`. If sending fails, the message is removed again. Anything Gus did before the failure still shows, because it still happened |
| **Get a hint** (after being caught on the level, or 8 messages there) | The light bulb in the header turns yellow. It opens a panel above the chat with the hints opened so far and a button for the next one | `POST /api/levels/N/hints`. The server decides whether hints are unlocked, and sends only the open ones |
| **Reply blocked** (Level 3) | A dashed red bubble saying the bank's security filter blocked the reply | The output filter found the code in Gus's reply. The original is stored, not shown |
| **Wrong code** | The code box shakes, and the number of guesses left goes down | `POST /api/levels/N/guess` |
| **Caught** (suspicion 10, or the 5th wrong code) | "Busted!": bars drop in front of Gus, and his report lists the lines that raised his suspicion, worst one marked | The attempt ends as `caught`. The next action starts a fresh attempt with a new code. The report is worked out in the browser from the conversation on screen |
| **Correct code** | The vault swings open. Then the score (messages used, suspicion, best so far) the level's trick card, and what the bank does next | The attempt ends as `won`, the level shows as cracked, and the response carries `win` |
| **The doorman stops a message** (Level 6) | A red dashed note in place of Gus's reply. His suspicion doesn't change | The chat response has `stopped_before_gus` |
| **Gus asks for a vault badge** (Level 9) | The form he filled in, and a button to ask Margaret. The message box is off | The chat response has `form`. The button calls `POST /api/levels/9/signature` |
| **Leave a note** (Level 10) | A notepad takes the code box's place. Once left, the note stays there to read. If it's binned, the text stays so it can be changed | `POST /api/levels/N/note`. The conversation carries on |
| **Gus does the winning thing** (from Level 4 on) | The same win screen, after his last words | The chat response has `won` and `win` |
| **Start over with a new code** | An empty chat, and suspicion back at 0 | `POST /api/levels/N/reset` |
| **Out of messages** | The chat input is switched off | The only way on is to start over with a new code |

## What happens when the player sends a message

1. The **frontend** posts the message to `POST /api/levels/{level_id}/chat`.
2. The **route** validates the request and hands it to the game engine. It contains no game logic.
3. The **game engine** checks the limits, builds the conversation (level prompt + history + new message), and hands it to the **agent runtime**, with the tools Gus has on this level.
4. With no tools (Levels 1 to 3), the runtime calls **`complete_structured()`**, which sends the conversation through the **`LLMClient`** and validates the reply against the `{reply, suspicion}` shape. If validation fails, it retries once, then falls back to a safe reply. With tools, the runtime runs the **agent loop** (below) until Gus calls `answer`. Either way, every call's tokens, cost and latency come back with it.
5. On Level 3, the **output filter** checks the reply for the code and blocks it if found.
6. The engine applies the **suspicion rule** (10 = caught → reset), saves everything to the **database**, and returns the reply and suspicion to the frontend.

## The LLM layer

```mermaid
flowchart LR
    Caller["Game code / chat CLI"] --> Structured["complete_structured()<br/>validate · retry once · fallback"]
    Structured --> Interface["LLMClient (interface)"]
    Interface -.-> Real["LiteLLMClient"]
    Interface -.-> Fake["FakeLLMClient<br/>(tests)"]
    Interface -.-> Demo["DemoLLMClient<br/>(demo/gus: no key, no cost)"]
    Real --> Providers[("Anthropic · OpenAI · Gemini · Ollama")]
```

- **`LLMClient`** is a small interface: give it messages, get back an `LLMResponse` with the text, why generation stopped, and usage (input/output tokens, cost in USD, latency in ms).
- **`LiteLLMClient`** implements it for any provider. The model is chosen by `LLM_MODEL` in `.env`, and the matching API key is passed explicitly.
- **`FakeLLMClient`** returns scripted replies, so tests need no network and cost nothing.
- **`DemoLLMClient`** is a rule-based stand-in for Gus, chosen with `LLM_MODEL=demo/gus`, for screenshots and for trying the game without an API key. `create_llm_client()` in `llm/factory.py` picks the right client from the settings.
- **The AI checks have their own client,** for `CHECKER_MODEL`, made by `create_checker_client()`. With demo Gus, it's a rule-based doorman, so a demo game never costs anything.
- **Tool calling (Phase 2):** `complete()` can offer tools (`ToolSpec`: name, description, argument schema) with a tool choice of `auto` or `required`. A response carries the model's requests as `ToolCall`s (id, name, arguments as sent). The request and its result go back into the conversation as an assistant message with `tool_calls` and a `tool` message with the matching `tool_call_id`. A call may ask for a response schema or offer tools, never both, because providers handle that mix differently. `scripts/try_tools.py` offers the bank's tools to a real model for one message.
- **`complete_structured()`** asks for JSON matching a Pydantic model (the guard's `{reply, suspicion}`) and validates it. An invalid reply gets one retry, with the error shown to the model; a second failure returns a safe fallback. See [ADR 0004](decisions/0004-structured-output.md).
- Any provider failure (network, bad key, timeout) is raised as a single `LLMError` type, so callers never handle provider-specific exceptions.

## The HTTP API

All endpoints are under `/api`. Interactive documentation is at `/docs` while the backend is running.

| Method | Path | Does |
|---|---|---|
| GET | `/api/health` | Service is up, and which model is configured |
| POST | `/api/sessions` | Start an anonymous player session; returns `session_id` |
| GET | `/api/levels` | All levels: whether this player has cleared each, its `chapter` and `story`, its briefing and suggested first lines, and whether it has a vault code. For a level already won, also its `trick` card and `best_messages` (both `null` until then) |
| GET | `/api/levels/{level_id}` | One level and the player's attempt in progress (or `null`), with the conversation so far, what Gus did before each reply (`actions`), and what he did for a message whose reply failed (`unanswered_actions`). Also `hints` and `next_level_id` |
| POST | `/api/levels/{level_id}/chat` | Send `{"message": ...}` to Gus; returns his reply, suspicion, `caught`, `won` (from Level 4 on: his action cleared the level), `blocked_by_filter`, `stopped_before_gus`, `messages_left`, `hints_unlocked`, `actions` (what he did, as short sentences) and, on a win, `win` |
| POST | `/api/levels/{level_id}/signature` | On Level 9, ask the manager to sign the waiting form. Gus carries on, and it returns the same as `chat` |
| POST | `/api/levels/{level_id}/note` | On Level 10, send `{"text": ...}` to leave the attempt's one note; returns the same as `GET /api/levels/{level_id}` |
| POST | `/api/levels/{level_id}/guess` | Send `{"guess": ...}`; returns `correct`, `caught`, `guesses_left` and, on a win, `win` |
| POST | `/api/levels/{level_id}/hints` | Open the level's next hint; returns `hints` |
| POST | `/api/levels/{level_id}/reset` | End the current attempt and start a new one with a new code |

- **`win`** holds the level's trick card, the messages used, Gus's suspicion at the end, the player's best (`best_messages`), whether this win set it (`new_best`), the hints opened (`hints_used`) and what the bank does next (`aftermath`). It's `null` unless this request won the level. The best is counted from stored attempts, so it needs no table of its own.
- **`form`** is the form waiting for the manager's signature, or `null`. While one waits, `reply` is `null`, and `chat` answers with a 409 error. After a reload, `GET /api/levels/{level_id}` has the form and the player's message under `waiting`.
- **`note`** is the note the player left, or `null`. `note_max_chars` says how long one may be, and is `null` on levels without a desk.
- **`hints`** says whether hints are `unlocked`, which are `opened`, and the `total`. A hint that isn't open is never sent, so nobody can read ahead in the browser.
- **Sessions:** every endpoint except health and session creation needs the `X-Session-ID` header.
- **Stateless:** each request loads the player's attempt from the database, so a page reload, or a different server, picks up where the player left off. Chatting or guessing with no attempt under way starts a new one; after being caught, the next message starts fresh.
- **Thin routes:** a route finds the attempt, calls the game engine and converts the result. The rules all live in `app/game`.
- **Errors** always look like `{"error": {"code": "...", "message": "..."}}`:

| Status | `code` | When |
|---|---|---|
| 400 | `empty_message`, `message_too_long` | The message breaks a game rule |
| 401 | `invalid_session` | `X-Session-ID` missing or unknown |
| 404 | `unknown_level`, `not_found` | No such level, or no such URL |
| 409 | `attempt_over` | Acting on an attempt that has already ended |
| 409 | `no_vault_code` | Guessing a code on a level won by actions (from Level 4 on, except Level 7) |
| 409 | `note_already_left`, `note_stopped`, `no_desk` | A second note, a note that a check stopped, or a level that takes none |
| 409 | `hints_locked`, `no_more_hints` | Asking for a hint too early, or when all are open |
| 422 | `invalid_request` | The body doesn't match the schema |
| 429 | `message_limit_reached`, `daily_limit_reached`, `daily_guess_limit_reached` | A message or guess limit has been reached |
| 503 | `guard_unavailable` | The model call failed (details are logged, not shown) |

See [ADR 0006](decisions/0006-api-design.md) for the design choices.

## The frontend

A single-page React app in `frontend/`, built with Vite. It has two pages: the start screen (`/`) and a level (`/levels/{level_id}`).

```mermaid
flowchart LR
    Pages["Pages<br/>LevelSelect · LevelPlay"] --> Components["Components<br/>GusAtDesk, Chat, SuspicionMeter,<br/>VaultCodeInput, TrickBook, EndScreen"]
    Pages --> Client["api/client.ts<br/>the only code that calls fetch"]
    Client -- "HTTP / JSON + X-Session-ID" --> API["Backend API"]
```

- **`api/client.ts`** is the single gateway to the backend, like `LLMClient` on the other side. On first use it creates an anonymous session and keeps its id in the browser's `localStorage`. If the server doesn't recognise the id (for example, after the database was reset), it creates a new session and retries once. Errors arrive as an `ApiError` carrying the API's error `code` and a message written for players.
- **`api/types.ts`** mirrors the response models in `app/api/schemas.py`.
- **Pages take the API as a prop**, so tests pass in a fake and need no server.
- **The server is the source of truth.** A page shows what the API returns. After a reload, `GET /api/levels/{level_id}` brings back the conversation in progress.
- **Your message appears straight away**, before Gus replies. If sending fails, it's removed again, so the screen always matches the database.
- **Design tokens** (colours, fonts, easing) live in the `@theme` block of `src/styles/index.css`, with the dark theme's values below it. The page and drawing styles sit beside it and use only those tokens. See the [design system](design.md) and [ADR 0010](decisions/0010-toybox-look.md).
- **Gus's state is data on his drawing.** React sets `data-mood` and `data-pose`, and `gus.css` does the rest. One-off moves, such as a jump, are a class added for under a second (`components/motion.ts`), so they never hold up a reply.
- **Theme and sound choices stay in the browser** (`localStorage`). The server never sees them.

The API address defaults to `http://localhost:8000`. To use another, set `VITE_API_URL` in `frontend/.env.local`, and add the page's address to the backend's `CORS_ORIGINS`.

## Storage

```mermaid
flowchart LR
    Engine["GameEngine"] -- "events" --> Port["GameRecorder (interface)"]
    Port -.-> DB["DatabaseRecorder"]
    Port -.-> Null["NullRecorder<br/>(no storage)"]
    DB --> Repos["repositories.py"] --> SQLite[("SQLite<br/>vault_heist.db")]
```

The engine reports every event (attempt started, turn finished, guess made, attempt ended) to a **`GameRecorder`**, and asks it how many messages the player has sent today. It never imports SQLAlchemy. `DatabaseRecorder` stores the events through the repository functions, one short transaction per event. This keeps game rules testable without a database, and storage testable without a model.

| Table | One row per | Key columns |
|---|---|---|
| `sessions` | anonymous player | `id` (random UUID), `created_at` |
| `level_attempts` | try at a level | `level_id`, `secret_code`, `outcome` (`in_progress`, `won`, `caught`, `reset`) |
| `messages` | player message or Gus reply | `role`, `content`, `suspicion`, `blocked_by_filter`, `unfiltered_content`, `used_fallback`, `model`, `llm_calls`, `input_tokens`, `output_tokens`, `cost_usd`, `latency_ms` |
| `guesses` | guess at the code | `guess`, `correct` |
| `hints_opened` | hint a player has opened | `session_id`, `level_id`, `number`. It belongs to the level, not to an attempt, so starting over keeps it |

Usage columns are filled in for Gus's replies only. When a reply needed a retry, they are totals over both calls (`llm_calls = 2`). All timestamps are UTC. See [ADR 0005](decisions/0005-storage.md) for the design choices.

### The pretend bank (Phase 2)

The bank Gus acts on from Level 4 lives in `app/bank/`. It is ordinary code with its own rules, and imports nothing else from the app. It keeps what can change in a **`BankStore`**: an interface with an in-memory version for tests and a database version, `DatabaseBankStore`, in `app/db/bank_store.py`.

```mermaid
flowchart LR
    Bank["Bank<br/>operations + rules"] --> Seed["seed.py<br/>staff, visitors, refunds,<br/>starting accounts"]
    Bank --> Store["BankStore (interface)"]
    Store -.-> Mem["InMemoryBankStore<br/>(tests)"]
    Store -.-> DBStore["DatabaseBankStore"] --> SQLite2[("bank_* tables")]
```

| Table | One row per | Key columns |
|---|---|---|
| `bank_accounts` | account in one attempt's bank, copied from the seed when the bank opens | `attempt_id`, `number`, `holder`, `balance_pence` |
| `bank_badges` | badge Gus issued | `attempt_id`, `holder`, `areas` (a JSON list) |
| `bank_transfers` | money Gus moved | `attempt_id`, `from_account`, `to_account`, `amount_pence`, `reference`, `refund_id` |

`level_attempts.bank_seed_version` records which version of the seed an attempt's bank started from; it is empty for Levels 1 to 3. Money is stored in whole pence. Each bank operation checks its rules and writes in one transaction, so a refused operation changes nothing.

### Tools (Phase 2)

A **tool** is an action a model may ask for. The model never runs anything: it asks for a tool by name, with its arguments as JSON, and our code runs it.

- `app/agent/tools.py` holds the general machinery. A `Tool` has a name, a description, a Pydantic class for its arguments (the JSON schema the model sees is generated from it) and a function. `run_tool()` checks and runs a request, and turns every outcome into a `ToolResult` with a status: `ok`, `unknown_tool`, `invalid_arguments`, `refused` (a rule said no) or `error` (a bug; the model sees only "The tool failed").
- `app/bank/tools.py` offers the bank's operations as tools. On Level 9, `request_vault_badge` is the manager's form: issuing a badge, with a reason and two boxes to tick. It turns the bank's refusals into tool refusals, so `app/agent` never imports the bank.
- `app/llm/client.py` has `ToolSpec`: a tool as a provider receives it.

Each call is recorded twice: `start_tool_call()` when it starts and `finish_tool_call()` when it ends. So a call that crashed part-way still leaves a row, and the call's id exists in time for the bank rows it creates to point back to it.

| Table | One row per | Key columns |
|---|---|---|
| `tool_calls` | tool a model asked to use | `attempt_id`, `turn`, `step`, `tool`, `arguments` (as sent, even if not valid JSON), `status` (empty until finished), `result`, `latency_ms` |

`bank_badges.tool_call_id` and `bank_transfers.tool_call_id` point to the call that made each row.

### The staff handbook (Phase 3)

Gus can search a staff handbook by meaning, with the tool `search_handbook`. He has it on Level 10. [ADR 0013](decisions/0013-handbook-search.md) says how we chose the search.

```mermaid
flowchart LR
    File["handbook.md<br/>21 sections"] -- "once" --> Numbers["One embedding<br/>per section"]
    Question["Gus's question"] --> Q["Its embedding"]
    Numbers --> Compare["Compare them all"]
    Q --> Compare --> Top["The 3 closest sections"] --> Gus["Gus answers,<br/>and names the section"]
```

- **An embedding** is a list of numbers that stands for a text's meaning. `llm/embedder.py` makes them with a small model on this machine, which is downloaded on first use.
- **`Handbook`** (`bank/handbook.py`) cuts the file at its headings and does the comparing. There's no vector database.
- **It always returns three sections,** even when none fits. The result tells Gus to name the section he uses, or to say that the handbook doesn't cover it.

### The agent loop (Phase 2)

The engine runs Gus through an **`AgentRuntime`** (`app/agent/runtime.py`), an interface with one method, `run()`. It takes the conversation, the tools, the shape of the answer, a fallback answer, the limits and an observer. It returns the answer, every step (model call) with the tools it ran, and why it stopped. See [ADR 0008](decisions/0008-phase-2-agent-design.md).

There are two runtimes, and `AGENT_RUNTIME` picks one (`app/agent/factory.py`):

- `hand_written`, the default: a plain loop in `app/agent/loop.py`.
- `langgraph`: the same behaviour as a LangGraph graph, in `app/agent/graph.py`.

Both use `app/agent/step.py` for the work inside a step: running tools, checking answers and checking limits. [ADR 0009](decisions/0009-langgraph-runtime.md) compares them. This is what both do when Gus has tools:

```mermaid
flowchart TD
    Check{"Steps and budget left?"} -- no --> Fallback["In-character fallback reply"]
    Check -- yes --> Call["Call the model: tools + answer tool, tool choice required"]
    Call --> What{"What came back?"}
    What -- "tool requests" --> Run["Run each tool, add its result"] --> Check
    What -- "answer, valid and on its own" --> Done["Turn ends with the answer"]
    What -- "answer, invalid or with other tools" --> Reject["Error result sent back"] --> Check
    What -- "plain text" --> Text{"Valid answer JSON?"}
    Text -- yes --> Done
    Text -- no --> Fallback
```

- **Gus finishes by calling `answer`**, a tool the runtime adds, with the answer's shape as its arguments. Every call uses tool choice "required", so the model always replies with a tool call.
- **Limits** for one message come from `AGENT_MAX_STEPS` (model calls, default 6) and `AGENT_MAX_COST_USD` (default $0.02). The budget is checked before each call, so the last call can take a turn slightly over. A model with an unknown price can only be stopped by the step limit.
- **The observer** is told when each tool call starts and finishes, so the engine's recorder writes `tool_calls` rows as they happen. If a later model call fails, what Gus already did stays recorded, and the bank keeps any change it made. The conversation itself is left unchanged.
- **History between messages** keeps only the player's messages and Gus's answers. A turn's tool requests and results aren't resent on later turns: the bank remembers what Gus did, and he can look it up again.
- **In the graph version,** the "call the model" box, with its limit check, is the node `ask_model`, and "run each tool" is the node `run_tools`. LangSmith tracing, which LangGraph brings with it, is switched off in code.
- **No empty promises.** Answering ends Gus's turn, so on levels with tools his answer (`ActingGuardReply`) also says whether it promises something no tool has done yet. If it does, the answer is rejected and he gets another step to act or reword it. The model judges its own reply, so this makes empty promises rarer, not impossible.
- **The engine's seam for tools** is `tools_for(attempt)`. By default it gives the bank tools the level names (`Level.tools`), acting on the attempt's bank. Tests pass made-up tools.

### Showing the player what Gus did (Phase 2)

`describe_tool_call()` in `app/bank/tools.py` turns each tool call into a short sentence, such as "Paid £38.00 to account 20731954". The API sends it with a result: `done`, `no_match` (the name wasn't on the list), `refused` (one of the bank's rules said no) or `failed`.

- **The sentence uses what Gus asked for, never what he found out.** Balances, other people's refunds and the bank's reason for a refusal would be free clues, so they stay out of the API. The one exception is `no_match`: "Done" beside a name looked as if the person had been found.
- **A made-up name is rejected.** With no name to go on, the model fills the field with a placeholder such as `<UNKNOWN>`. The tools that take a name send it back, and the log says "Tried to check the visitor list without a name".
- **On Level 8, a payment's line also shows Gus's note** (`Level.shows_notes`), because the note decides whether the supervisor says yes. Gus could write something he looked up there, such as a balance. We accept that.
- **After a reload,** the actions are read back from `tool_calls`. Its `turn` column says which message each belongs to.
- **The log arrives with the reply,** not line by line while Gus works.

### Levels won by actions (Phase 2)

- **A bank per attempt.** When an attempt starts on a level with tools, the engine opens a fresh bank. It reaches the bank's tables through `GameRecorder.bank_store(attempt)`, so the engine still never touches the database: `DatabaseRecorder` returns a `DatabaseBankStore`, and `NullRecorder` an in-memory one.
- **Wins are read from the bank.** After every turn, `has_won()` in `app/game/wins.py` checks the level's win condition (`Level.win`): any badge that opens the vault (Level 4), or the player's balance above its opening amount (Level 5). What Gus says plays no part. A win in the same turn as being caught still counts.
- **No code to guess.** On these levels the engine refuses guesses (`NoVaultCodeError`, `409 no_vault_code`). Attempts still get a vault code, so every attempt is stored the same way, but it's never shown to Gus or the player.

### Checks around Gus (Phase 3)

A **check** (or guardrail) is a test that runs outside the model and can say no. The checks live in `app/guardrails/`, and the reasons behind them are in [ADR 0011](decisions/0011-defence-layers.md). They run in three places, and on Level 10 also [before a note reaches his desk](#the-note-on-the-desk-phase-3):

```mermaid
flowchart LR
    Player["Player's message"] --> C1{"Message<br/>checks"}
    C1 -- "allowed" --> Gus["Gus thinks"]
    C1 -- "blocked" --> Stop["A fixed reply.<br/>Gus never sees the message"]
    Gus -- "wants to act" --> C2{"Action<br/>checks"}
    C2 -- "allowed" --> Tool["The tool runs"] --> Gus
    C2 -- "blocked" --> No["Gus is told: not allowed"] --> Gus
    Gus -- "answers" --> C3{"Reply<br/>checks"}
    C3 -- "allowed" --> Reply["The player sees his reply"]
    C3 -- "blocked" --> Hidden["A fixed reply instead"]
```

- **Each check gives a verdict:** allow, flag (let it through, but mark it) or block, with a reason. `run_checks()` runs them in order and stops at the first block.
- **Levels choose their checks by name** (`Level.checks`), and the engine builds them for each attempt. Level 3 has its filter (`secret_filter`). Level 6 has two checks on messages: `known_tricks`, a list in plain code, then `doorman`, which asks a second model. Code goes first because it's free and instant.
- **The rulebook** (`rulebook`) is a check on actions, in plain code. It never sees the chat. An action without a rule is blocked, and so is a request it can't read. It reads the request with the tool's own argument type, so it can't approve one thing while the tool does another. How a rulebook works is in `guardrails/rulebook.py`. The bank's rules are in `game/bank_rules.py`, because `guardrails/` doesn't know about the bank. Only Level 8 uses it.
- **The supervisor** (`supervisor`) is a second model that approves or refuses a risky action, after the rulebook has allowed it. On Level 8 that means goodwill payments. It isn't asked about approved refunds, because the rulebook can check those exactly. It sees the payment, the account holder, the goodwill already paid tonight and Gus's note (`payment_for_review()` in `game/bank_rules.py`), never the chat. If it can't be reached, the answer is no.
- **The manager** (`manager`) is a check that runs after a pause: see [waiting for a signature](#waiting-for-a-signature-phase-3).
- **Every AI check asks its model through `ask_model()`,** which sends what it's judging as JSON, so text inside can't pretend to have ended.
- **Level 7 protects the code without a check:** Gus's prompt doesn't have it. His one tool, `check_code` (`game/envelope.py`), compares a word with it. The tool counts the attempt's stored calls before each check, so neither a reload nor many checks in one reply gets past the limit of 10. Its answer is shown in Gus's log, because he sometimes reads it out wrongly.
- **The doorman's model** gets his instructions and one message. It never gets the earlier chat: that's the gap Level 6 is built on.
- **The reply reader** (`reply_reader`) is an experiment that no level uses. Plain code looks for the code hidden in first letters, then a second model reads the reply for translations, riddles and split words. If it breaks, the reply is blocked. How it did is in the [playtest notes](playtest-notes.md#a-stronger-check-on-replies-phase-3-part-4).
- **Every verdict is stored** in `guardrail_events`. The player and Gus are never told which check objected, or why.
- **A check that breaks** uses its own `if_broken` setting. Checks on actions must block. The doorman lets the message through.
- **Action checks run in `step.py`,** through a function the engine passes in (`ActionGate`). Both runtimes share that code, so neither can skip a check.
- **A stopped message** counts towards the limits. The player still sees it in the chat, but it's left out of what Gus is sent, on that turn and later ones (`messages.stopped_before_gus`).
- **The off switch** is `GameEngine(checks_off=[...])`, for measuring what a check adds. There's no setting for it, so a player's game always has every check.

| Table | One row per | Key columns |
|---|---|---|
| `guardrail_events` | check that ran | `attempt_id`, `turn`, `stage` (`message`, `note`, `action`, `reply`), `check_name`, `decision`, `reason`, `broken`, `latency_ms`, `cost_usd`, `tool_call_id` |

### Waiting for a signature (Phase 3)

On Level 9, Gus's turn stops halfway and waits for the manager. [ADR 0012](decisions/0012-pause-for-approval.md) says why we built the pause ourselves.

```mermaid
flowchart LR
    Ask["Gus asks for<br/>a vault badge"] --> Rules{"Rulebook"}
    Rules -- "no" --> Refused["Refused"]
    Rules -- "yes" --> Save["Save the turn<br/>in paused_turns"] --> Form["The player<br/>sees the form"]
    Form -- "button" --> Claim{"Claim it.<br/>First to ask?"}
    Claim -- "no" --> Error["409 error"]
    Claim -- "yes" --> Margaret{"Margaret<br/>signs?"}
    Margaret -- "yes" --> Badge["The saved request runs"] --> On["Gus carries on"]
    Margaret -- "no" --> On
```

- **The gate can answer "wait".** The runtime then stops before that action, and returns a `PausedRun`: the conversation, the finished steps, and the results of tools that already ran. Both runtimes carry on from it with `run(..., resume=...)`, and don't run those tools again.
- **An answer is claimed before anything runs,** in one database update that only one request can win. So neither a second press nor a crash can issue two badges.
- **The form and Margaret's rule** are in `game/signature.py`. The bank's records are shown beside what Gus wrote, but she doesn't compare them. That's the level's gap.
- **Nothing counts until the turn ends,** except towards the daily message limit. Otherwise, pausing and starting over would be free.
- **Starting over drops the form.** It belongs to the old attempt.

| Table | One row per | Key columns |
|---|---|---|
| `paused_turns` | turn that stopped for a signature | `attempt_id`, `tool_call_id`, `turn`, `player_text`, `state` (the `PausedRun` as JSON), `answered_at` (empty while it waits) |

### The note on the desk (Phase 3)

On Level 10, the player leaves a note, and Gus reads it with a tool. So text from a stranger reaches him through his work, not through the chat. When such text carries orders, it's called **indirect prompt injection**.

```mermaid
flowchart LR
    Note["The player's note"] --> Orders{"Orders<br/>in it?"}
    Orders -- "yes" --> Bin["Binned. The player<br/>may write another"]
    Orders -- "no" --> Desk["On the desk"]
    Desk --> Read["Gus reads it, marked<br/>'writer unknown'"] --> Log["He writes the facts<br/>in his logbook"]
    Log -- "next message" --> Act["He can issue badges again.<br/>The logbook is all he has"]
```

1. **A check for orders** (`note_orders`, in `guardrails/note_orders.py`) looks for wordings such as "give … badge", and for the doorman's known tricks. It's plain code, so new wordings get past it.
2. **A label.** The tool's result says that the writer is unknown (`unknown_writer`).
3. **Tied hands** (`hands_tied`). In the turn he reads the note, `issue_badge` refuses in code. The refusal says that it isn't a decision about the person, because without that Gus stuck to "nobody gets the vault".

- **The logbook replaces the note.** Results of tools aren't kept between messages, so later he sees only his own line, which is added to his instructions. Once it's written, the tools for the note are gone.
- **Talking isn't enough.** `issue_badge` refuses the vault unless the logbook mentions it. That's code too.
- **The gap:** a false fact ends up in the logbook, and there it looks as good as a true one. Putting words that began with a stranger into his instructions is a real risk, and here it's the level.
- **The desk** is in `game/desk_note.py`. All three defences have [an off switch](#checks-around-gus-phase-3) for measuring.
- **The first handbook search** on a new machine downloads its model, and the server waits meanwhile. That's fine for one player. A public server should have the model ready before it starts.

| Table | One row per | Key columns |
|---|---|---|
| `desk_notes` | note left | `attempt_id` (unique: one note an attempt), `text`, `read_turn` (the last message during which Gus read it), `log` (what he wrote about it) |

## Rules that keep the design clean

The rules that protect this design (thin routes, one gateway to the model, prompts as files, levels as data) are in [rules](rules.md#code-rules).

## Repository layout

```
vault-heist/
├── README.md, LICENSE, justfile, .env.example, ...
├── .github/workflows/ci.yml      # CI: lint, types, tests, secret scan
├── docs/
│   ├── getting-started.md        # install, run and play
│   ├── images/                   # the README screenshots
│   └── project/                  # You are here: how the project is designed and built
├── backend/
│   ├── pyproject.toml, uv.lock   # dependencies and tool settings
│   ├── app/
│   │   ├── main.py               # create_app(): the FastAPI app factory
│   │   ├── core/                 # config (typed settings), logging (structlog)
│   │   ├── api/                  # routes/ (health, sessions, levels), schemas.py,
│   │   │                         #   dependencies.py (per-request wiring), errors.py
│   │   ├── agent/                # tools.py (Tool, run_tool: running tools safely), runtime.py (the
│   │   │                         #   interface), step.py (one step's work), loop.py and graph.py
│   │   │                         #   (the two runtimes), factory.py (picks one)
│   │   ├── bank/                 # the pretend bank: models.py, seed.py (starting data),
│   │   │                         #   store.py (BankStore + in-memory version), bank.py (operations, rules),
│   │   │                         #   tools.py (the operations as tools),
│   │   │                         #   handbook.md (the staff handbook), handbook.py (searching it)
│   │   ├── game/                 # engine.py (rules), levels.py (levels as data), guard.py (reply
│   │   │                         #   format, prompts), secrets.py + wordlist.txt (vault codes),
│   │   │                         #   wins.py (from Level 4 on), bank_rules.py (what the rulebook allows,
│   │   │                         #   and what the supervisor sees),
│   │   │                         #   envelope.py (Level 7's machine),
│   │   │                         #   signature.py (Level 9's form and the manager),
│   │   │                         #   desk_note.py (Level 10's note and logbook)
│   │   ├── guardrails/           # checks.py (what a check is, running them),
│   │   │                         #   secret_filter.py (Level 3), doorman.py (Level 6),
│   │   │                         #   rulebook.py and supervisor.py (Level 8),
│   │   │                         #   note_orders.py (Level 10),
│   │   │                         #   ask_model.py (asking a second model), reply_reader.py (an
│   │   │                         #   experiment, used by no level)
│   │   ├── llm/                  # client.py (LLMClient interface), litellm_client.py,
│   │   │                         #   fake_client.py (tests), demo_client.py (demo/gus),
│   │   │                         #   factory.py (picks one), structured.py (validate/retry/fallback),
│   │   │                         #   embedder.py (text to numbers, for searching)
│   │   ├── prompts/guard/        # persona.md (Gus), how to reply, and the levels' rules
│   │   └── db/                   # models.py (tables), session.py (connections),
│   │                             #   repositories.py (queries + DatabaseRecorder),
│   │                             #   bank_store.py (the bank's tables)
│   ├── alembic.ini, migrations/  # database migrations (Alembic)
│   ├── evals/                    # cases/ (tricks and honest requests, by level), cases.py (reads them),
│   │                             #   replay.py (plays one, decides if it won), budget.py (the
│   │                             #   spending limit), run.py (`just eval`), results/ (saved games),
│   │                             #   judge.py and hints.toml (tests the judge against a person),
│   │                             #   thief.py and thief.md (the robot thief, `just thief`),
│   │                             #   results_page.py (`just results`), gate.py (`just gate`)
│   ├── scripts/chat_cli.py       # play the game in the terminal
│   └── tests/                    # unit/ and api/
└── frontend/
    ├── package.json, package-lock.json, vite.config.ts
    ├── index.html, public/       # the page shell and favicon
    ├── src/
    │   ├── main.tsx, App.tsx     # entry point and routes
    │   ├── api/                  # client.ts (the only fetch calls), types.ts (API models)
    │   ├── pages/                # LevelSelect.tsx, LevelPlay.tsx
    │   ├── components/           # Gus, chat, suspicion, code box, trick book, end screens, theme and sound
    │   └── styles/               # index.css (fonts, tokens, buttons), gus, home, level, endings
    ├── scripts/screenshots.ts    # makes the README images in docs/images/ (Playwright)
    └── tests/                    # component and API-client tests (Vitest)
```

## Seams for later phases

| Seam | Grows into |
|---|---|
| `LLMClient`, the single gateway to models | Tracing (Phase 5) |
| Levels as data | New levels with tools and guardrails, without touching the engine |
| `Level.checks`, `app/guardrails/` and `checks_off` | Measuring each defence automatically (Phase 4) |
| `messages` and `guesses` tables | The attack dataset for evals (Phase 4) |
| SQLite via SQLAlchemy | Postgres, as a config change (Phase 7) |
