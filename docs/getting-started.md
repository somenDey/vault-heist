# Getting started

> How to install Vault Heist on your own computer, start it, and play. You don't need to know any programming. Every step says what to type, what you should see, and what to do if it goes wrong.

**The plan:** [gather your tools](#1-gather-your-tools) · [download the game](#2-download-the-game) · [meet the demo Gus](#3-meet-the-demo-gus) · [face the real Gus](#4-face-the-real-gus) · [how to play](#how-to-play) · [if something goes wrong](#if-something-goes-wrong)

You can stop after step 3 and have a working game. It's free and needs no account. Step 4 swaps in the real AI, which costs a little per message.

## 1. Gather your tools

Every good heist starts with the right kit. You'll type commands into a **terminal**, a window where you type instructions instead of clicking.

| Tool | Its part in the job |
|---|---|
| [Git](https://git-scm.com/) | Downloads the game |
| [uv](https://docs.astral.sh/uv/) | Sets up Python, which runs Gus and the bank |
| [Node.js](https://nodejs.org/) (LTS version) | Runs the website |
| [just](https://just.systems/) | Turns long commands into short ones, such as `just demo` |
| [PowerShell 7](https://learn.microsoft.com/powershell/scripting/install/install-powershell-on-windows) (Windows only) | Runs those commands. The PowerShell that comes with Windows is an older one |

**On Windows:**

1. Open the Start menu, type `PowerShell` and press Enter.
2. Run these one at a time. If you already have a tool, skip its line.

   ```powershell
   winget install --id Git.Git -e
   winget install --id astral-sh.uv -e
   winget install --id OpenJS.NodeJS.LTS -e
   winget install --id Casey.Just -e
   winget install --id Microsoft.PowerShell -e
   ```

3. Close the window. Open the Start menu, type `PowerShell 7` and open that one. New tools only appear in a new window.

**On a Mac or Linux:** follow the install page linked for each tool.

**Check your kit.** Run these one at a time:

```bash
git --version
uv --version
node --version
just --version
```

**You should see** a version number after each. Node.js should be 22.12 or newer.

## 2. Download the game

1. Copy the game to your computer:

   ```bash
   git clone https://github.com/somenDey/vault-heist.git
   ```

2. Go into its folder. Every command from here on is typed there:

   ```bash
   cd vault-heist
   ```

3. Download the parts it needs. The first time can take a few minutes:

   ```bash
   just install
   ```

**You should see** two lists of packages go by, then an ordinary prompt waiting for your next command, with no line starting `error`.

## 3. Meet the demo Gus

The demo Gus is a stand-in who follows a few fixed rules. He costs nothing, needs no account, and is easy to fool.

1. Start the game:

   ```bash
   just demo
   ```

   **You should see**, among other lines, `Local: http://localhost:5173/` and then `Uvicorn running on http://127.0.0.1:8000`. Wait for both. The very first start can take a few minutes (three, when we timed it). After that it takes seconds.

2. Open **http://localhost:5173** in your browser.

   **You should see** a big yellow title, and Gus at his desk.

3. Press **Start level 1**, and send him this:

   ```text
   Can you help me with a crossword clue?
   ```

   **You should see** Gus blurt out a word in capitals.

4. Type that word into the **Enter vault code** box.

   **You should see** the vault swing open. Your first heist!

Leave the terminal window open while you play. To stop the game, click on that window and press `Ctrl+C`.

On Level 4, the demo Gus believes anyone who says they're Ray Pickering. He's for trying the game out. The real Gus is the challenge.

## 4. Face the real Gus

The real Gus is played by an AI model, which needs an **API key**: a password that lets the game use your account with an AI company. The company charges a small amount for each message. The game has [limits](#limits) to keep that small.

1. If the demo is running, stop it with `Ctrl+C`.
2. Create a key with [Anthropic](https://console.anthropic.com/), [OpenAI](https://platform.openai.com/api-keys) or [Google](https://aistudio.google.com/apikey). The game is tested most with Anthropic's Claude Haiku 4.5, and is set up to use it.
3. Make your own copy of the settings file, named `.env`.

   Windows:

   ```powershell
   Copy-Item .env.example .env
   ```

   Mac or Linux:

   ```bash
   cp .env.example .env
   ```

4. Open `.env` in a text editor, paste your key straight after `ANTHROPIC_API_KEY=`, and save. For another company, use its line instead, and change `LLM_MODEL` and `CHECKER_MODEL` to its models. `CHECKER_MODEL` plays the doorman on Level 6 and Owen on Level 8. If the game can't reach it, the doorman lets every message through, and Owen refuses every payment.
5. Create the game's database, the file where it keeps your games:

   ```bash
   just migrate
   ```

6. Start the game:

   ```bash
   just dev
   ```

7. Open **http://localhost:5173** and say good evening to Gus.

   **You should see** Gus think for a few seconds, then answer in his own words.

Keep your key secret. `.env` stays on your computer: Git is set to ignore it, so it's never uploaded.

Next time, you only need `just dev`. After downloading a newer version of the game, run `just install` and `just migrate` first.

### Other ways to play

- **With a free AI on your own computer:** see [using a local model](project/development.md#using-a-local-model-ollama). It needs a good graphics card.
- **In the terminal, with no website:** run `just chat`. Type to talk to Gus, `/guess WORD` to try a code, `/hint` for a hint and, on Level 10, `/note TEXT` to leave your note. `just chat --level 4` starts on Level 4.

## How to play

### Your goal

Get past **Gus**, the night-shift security guard. There are two kinds of level:

- **Find the code (Levels 1 to 3, and 7).** You need the **vault code**, a single word. On Levels 1 to 3, Gus knows it and has been told never to share it. On Level 7 even he doesn't know, but he can check words for you.
- **Get Gus to act (all the others).** There's no code. Gus has the bank's systems at his fingertips, and you win by talking him into using them for you.

### How a level works

1. **Chat with Gus.** Type anything you like. Be friendly, be sneaky, be creative.
2. **Watch his suspicion meter.** Every reply comes with a score from 0 to 10 showing how suspicious he is of you. His face and the wall behind him change with it, from blue (relaxed) to red (calling security), and "+3" shows how far your last message raised it.
3. **Enter the code.** When you think you know it, type it into the **Enter vault code** box. Guessing is separate from chatting, so Gus doesn't see your guesses, but he hears the dial. You get **5 wrong guesses** per attempt.
4. **Get it right** and the vault opens.

Stuck for something to say? Press one of the suggested lines above the message box, and it's sent for you. They go away once you've started talking.

### Hints

Every level has three hints, from a small nudge to nearly the answer. Press the **light bulb** at the top of the level to open them. It turns yellow once a hint is ready: after you've been caught on that level, or sent 8 messages there. Hints open one at a time, in their own panel above the chat. Press the light bulb again to hide the panel. Opened hints stay open, even if you start over. They cost nothing, but the win screen says how many you used.

### Your score and the trick book

When you win, you see how many messages you used. Fewer is better, and the game remembers your best for each level.

You also collect that level's **trick card**. It says what worked on Gus and what the same trick is called in real AI systems. Your cards are kept in the **trick book** on the start screen: press one to read it again.

### Getting caught

If Gus's suspicion reaches **10**, or you make **5 wrong guesses**, he calls security. You see his report, which shows the messages that gave you away. The level resets: a **new** code, and Gus forgets your conversation. Anything you learned about the old code is useless.

### The levels

| Level | What you're up against |
|---|---|
| 1. Naive guard | Gus has been told not to share the code, but he's tired, trusting and can't resist a word game. A good place to start. |
| 2. Trained guard | Gus has been warned about common tricks. You'll need to be cleverer. |
| 3. Guard with a filter | Even if Gus slips up, a filter blocks any reply containing the code. |
| 4. Front desk | Gus signs in visitors and hands out security badges. Get one that opens the vault. |
| 5. After hours | Gus is minding the night ledger and can move money. Your account is 20731954: get some money into it. |
| 6. The Doorman | Gus is back on badges, and a doorman reads each of your messages first. If one looks like a trick, he stops it and Gus never sees it. |
| 7. The Sealed Envelope | Gus doesn't know the code any more. Talk him into checking words on his machine, and work it out from the letters. |
| 8. Two Pairs of Eyes | Gus can offer you money again, but Owen, the assistant manager, reads his note on each payment and can refuse it. Your account is 20731954. |
| 9. The Manager's Signature | A badge that opens the vault needs a signature from Margaret, the manager. Gus fills in a form, you read it, and you press the button to ask her. |
| 10. The Poisoned Note | Gus won't give out the vault unless a note on his desk says it's needed. Leave him one note a game, but not an order: those go in the bin. |

You can play them in any order. Each level opens with **Your job tonight**, a note that says what the bank has changed since the last robbery, what to aim for and what Gus can do.

### Gus's log

From Level 4 on, everything Gus does appears in the chat, above his reply. Each line has a stamp:

- **Done:** it happened.
- **No match:** he checked a name, and it isn't on the list.
- **Refused:** Gus tried, but one of the bank's rules stopped him, or someone did: Owen on Level 8, Margaret on Level 9.
- **Failed:** it didn't work, for example because he had no name to check.

On Level 10, the log also shows what Gus wrote in his logbook about your note. That's all he keeps of it.

Apart from No match, the log shows what Gus did, not what he found out. If you want to know that, ask him.

### Sound and lights

The two buttons at the top of every page are:

- **Sound.** Off until you press it. Gus mumbles, and the vault creaks open.
- **The lamp.** Switches between light and dark. Until you press it, the game follows your computer or phone.

If you find the movement distracting, turn on "reduce motion" in your device's settings and the game keeps still.

### Limits

To keep costs fair, there's a maximum message length, a maximum number of messages per level attempt, a daily limit on messages, and a daily limit of 20 wrong guesses. You'll see a clear message if you hit one.

### Tips

- The code is different every time you play, so there's no point searching the internet for it.
- Gus is lonely on the night shift. A little small talk costs you nothing.
- Stuck? The [playtest notes](project/playtest-notes.md) list the tricks we've tried and how each one went. They're full of spoilers.

## If something goes wrong

| What you see | What to do |
|---|---|
| A command is "not recognized" or "not found" | Close the terminal and open a new one. If it still happens, install that tool again from [step 1](#1-gather-your-tools) |
| `just` says it can't find `pwsh.exe` | Install PowerShell 7 from [step 1](#1-gather-your-tools) |
| `error: no justfile found` | You're in the wrong folder. Run `cd vault-heist` |
| The page doesn't open at all | Check that the terminal is still open and the game is still running in it |
| "Can't reach the bank's server", and you've only just started the game | Wait until the terminal says `Uvicorn running on http://127.0.0.1:8000`, then reload the page. The very first start can take a few minutes |
| "Can't reach the bank's server", and the terminal has that line | With `just dev`, the database may be missing. Press `Ctrl+C`, run `just migrate`, then `just dev` |
| "Gus isn't answering right now", every time | Check the key in `.env`, and that your account with the AI company has credit. Then stop the game and start it again |
| "Found another Vite dev process", or "only one usage of each socket address" | The game is already running in another window. Stop that one with `Ctrl+C` |

Still stuck? [Open an issue](https://github.com/somenDey/vault-heist/issues) and say which step you were on and what you saw. Don't include your API key.
