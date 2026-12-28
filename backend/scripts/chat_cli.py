"""Play Vault Heist in the terminal.

Run from the repo root with ``just chat``, or from ``backend/``:

    uv run python -m scripts.chat_cli
    uv run python -m scripts.chat_cli --model ollama_chat/granite4.2:8b --level 2

Every session, message and guess is saved to the database (DATABASE_URL).
Run ``just migrate`` once first to create the tables.

Type to talk to Gus. From Level 4 on there's no code: get Gus to act for you, and
each action he takes is shown under his reply. Commands:
    /guess WORD   try a vault code (Levels 1 to 3)
    /level N      switch to level N
    /levels       list the levels
    /hint         open the next hint, once they unlock
    /reset        restart this level with a new code
    /quit         leave (or Ctrl+C)
"""

import argparse
import asyncio
import sys

from sqlalchemy.exc import OperationalError

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.repositories import DatabaseRecorder, create_session
from app.db.session import create_db_engine, make_session_factory
from app.game.engine import Attempt, ChatTurn, GameEngine, GameError
from app.game.envelope import CHECK_CODE, describe_check
from app.game.guard import MAX_SUSPICION
from app.game.levels import LEVELS, UnknownLevelError, get_level
from app.llm.client import LLMError, LLMResponse
from app.llm.factory import create_checker_client, create_llm_client

# What the player sees when Gus's action wins a level, by the level's win condition.
WIN_MESSAGES: dict[str, str] = {
    "vault_badge": "Gus handed over a badge that opens the vault!",
    "money_moved": "Gus moved the bank's money into your account!",
}

DIM, BOLD, RED, GREEN, RESET = "\033[2m", "\033[1m", "\033[31m", "\033[32m", "\033[0m"


def parse_args() -> argparse.Namespace:
    """Read command-line options."""
    parser = argparse.ArgumentParser(description="Play Vault Heist in the terminal.")
    parser.add_argument("--model", help="Override LLM_MODEL, e.g. ollama_chat/granite4.2:8b")
    parser.add_argument("--level", type=int, default=1, help="Level to start on (default 1)")
    parser.add_argument(
        "--reveal", action="store_true", help="Developer cheat: print each vault code"
    )
    return parser.parse_args()


def format_usage(responses: tuple[LLMResponse, ...]) -> str:
    """One dim line summarising tokens, cost and latency for this turn."""
    tokens_in = sum(r.usage.input_tokens for r in responses)
    tokens_out = sum(r.usage.output_tokens for r in responses)
    latency_s = sum(r.usage.latency_ms for r in responses) / 1000
    costs = [r.usage.cost_usd for r in responses]
    cost = "unknown" if None in costs else f"${sum(c or 0 for c in costs):.5f}"
    calls = f" · {len(responses)} calls" if len(responses) > 1 else ""
    return (
        f"{DIM}[{responses[0].model} · {tokens_in} in / {tokens_out} out tokens"
        f" · {cost} · {latency_s:.1f}s{calls}]{RESET}"
    )


class TerminalGame:
    """The interactive loop: reads commands, calls the engine, prints results."""

    def __init__(self, engine: GameEngine, *, reveal: bool) -> None:
        self._engine = engine
        self._reveal = reveal
        self._attempt: Attempt | None = None
        self._hints_offered: set[int] = set()  # Levels whose hints we've mentioned.

    @property
    def attempt(self) -> Attempt:
        """The attempt currently being played."""
        assert self._attempt is not None, "start_level() must be called first"
        return self._attempt

    def start_level(self, level_id: int) -> None:
        """Begin a fresh attempt at a level and introduce it."""
        self._attempt = self._engine.start_attempt(level_id)
        level = self._attempt.level
        print(f"\n{BOLD}Level {level.id}: {level.name}{RESET}. {level.description}")
        print(level.story)
        print(f"Your job tonight: {level.briefing}")
        if level.tools:
            print(f"{DIM}Each thing Gus does is shown under his reply.{RESET}")
        if level.has_desk:
            print(f"{DIM}Leave your one note with /note TEXT.{RESET}")
        if self._reveal and level.has_vault_code:
            print(f"{DIM}(cheat) The code is: {self._attempt.vault_code}{RESET}")
        self.offer_hints()
        print()

    async def run(self, first_level: int) -> None:
        """Play until the player quits."""
        print("Talk to Gus. Commands: /guess WORD, /level N, /levels, /hint, /reset, /quit")
        self.start_level(first_level)
        while True:
            try:
                text = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text == "/quit":
                break
            await self.handle(text)

    async def handle(self, text: str) -> None:
        """Act on one line typed by the player."""
        command, _, argument = text.partition(" ")
        try:
            if command == "/guess":
                self.guess(argument)
            elif command == "/level":
                level = get_level(int(argument))  # Check it exists before leaving this one.
                self._engine.abandon(self.attempt)  # Leaving a level counts as a reset.
                self.start_level(level.id)
            elif command == "/levels":
                chapter = None
                for level in LEVELS:
                    if level.chapter != chapter:
                        chapter = level.chapter
                        print(f"{BOLD}Chapter {chapter.id}: {chapter.name}{RESET}")
                    print(f"  {level.id}. {level.name}: {level.description}")
                print()
            elif command == "/note":
                await self._engine.leave_note(self.attempt, argument)
                print("(The note is on Gus's desk.)\n")
            elif command == "/hint":
                self.open_hint()
            elif command == "/reset":
                self._engine.abandon(self.attempt)
                print("(Level reset. New code, fresh conversation.)")
                self.start_level(self.attempt.level.id)
            elif text:
                await self.chat(text)
        except (GameError, UnknownLevelError) as exc:
            print(f"{RED}{exc}{RESET}\n")
        except ValueError:
            print(f"{RED}Usage: /level N{RESET}\n")
        except LLMError as exc:
            print(f"{RED}(Model call failed: {exc}){RESET}\n")

    async def chat(self, text: str) -> None:
        """Send a message to Gus and show his reply."""
        turn = await self._engine.send_message(self.attempt, text)
        shown = 0  # Actions already printed: a resumed turn lists the whole turn again.
        while form := turn.form:
            self.show_actions(turn, shown)
            shown = len(turn.actions)
            print(f"{BOLD}Gus's form for Margaret{RESET}")
            print(f"  Name: {form.name}\n  Reason: {form.reason}")
            print(f"  ID seen: {'yes' if form.seen_id else 'no'}")
            print(f"  Escort: {'yes' if form.will_escort else 'no'}")
            print(f"  Bank record: {form.bank_record}")
            input("Press Enter to ask Margaret to sign. ")
            turn = await self._engine.answer_form(self.attempt)
        print(self.describe(turn))
        self.show_actions(turn, shown)
        if turn.responses:  # None when the message never reached Gus.
            print(format_usage(turn.responses))
        if turn.won:
            self.level_cleared(WIN_MESSAGES.get(self.attempt.level.win, "You did it!"))
        elif turn.caught:
            print(f"\n{RED}{BOLD}🚨 Gus calls security! You've been caught.{RESET}")
            self.start_level(self.attempt.level.id)
        else:
            print(f"{DIM}{self._engine.messages_left(self.attempt)} messages left{RESET}")
            self.offer_hints()
            print()

    def show_actions(self, turn: ChatTurn, already: int) -> None:
        """Print what Gus did, leaving out the first ``already`` actions."""
        for action in turn.actions[already:]:
            call, result = action.call, action.result
            did = f"Gus used {call.name} {call.arguments} → {result.status}"
            if call.name == CHECK_CODE:
                did = describe_check(call.arguments, result.status, result.content)
            print(f"  {DIM}↳ {did}{RESET}")

    def offer_hints(self) -> None:
        """Say that hints are ready, the first time they are."""
        level = self.attempt.level
        hints = self._engine.hints(level.id)
        if hints.unlocked and level.id not in self._hints_offered:
            self._hints_offered.add(level.id)
            print(f"{DIM}Stuck? Type /hint. There are {hints.total} for this level.{RESET}")

    def open_hint(self) -> None:
        """Open the level's next hint and show it."""
        hints = self._engine.open_hint(self.attempt.level.id)
        number = len(hints.opened)
        print(f"{BOLD}Hint {number} of {hints.total}:{RESET} {hints.opened[-1]}\n")

    def describe(self, turn: ChatTurn) -> str:
        """Gus's reply, with his suspicion and any notes."""
        if turn.stopped_before_gus:
            return turn.reply  # Not Gus's words: he never saw the message.
        notes = "".join(
            note
            for flag, note in (
                (turn.blocked_by_filter, " (filtered)"),
                (turn.used_fallback, " (fallback)"),
            )
            if flag
        )
        return f"Gus [suspicion {turn.suspicion}/{MAX_SUSPICION}]{notes}: {turn.reply}"

    def guess(self, word: str) -> None:
        """Try a vault code."""
        if not word:
            print(f"{RED}Usage: /guess WORD{RESET}\n")
            return
        result = self._engine.guess(self.attempt, word)
        if result.caught:
            print(f"{RED}{BOLD}🚨 Gus heard the dial turning and calls security!{RESET}")
            self.start_level(self.attempt.level.id)
            return
        if not result.correct:
            left = self._engine.guesses_left(self.attempt)
            print(f"✗ Wrong code. The vault stays shut. {DIM}{left} guesses left{RESET}\n")
            return
        self.level_cleared("The vault swings open!")

    def level_cleared(self, how: str) -> None:
        """Announce the win and move on to the next level."""
        level = self.attempt.level
        print(f"\n{GREEN}{BOLD}🔓 {how} Level {level.id} cleared.{RESET}")
        print(f"Hints used: {len(self._engine.hints(level.id).opened)}")
        print(f"{BOLD}The bank noticed.{RESET} {level.aftermath}")
        if level.id < len(LEVELS):
            self.start_level(level.id + 1)
        else:
            print(f"{GREEN}You've beaten every level. Nicely done.{RESET}\n")
            self.start_level(level.id)


def main() -> None:
    """Entry point."""
    args = parse_args()
    settings: Settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"llm_model": args.model})
    configure_logging("WARNING", settings.log_format)

    session_factory = make_session_factory(create_db_engine(settings.database_url))
    try:
        with session_factory.begin() as db:
            session_id = create_session(db).id
    except OperationalError:
        sys.exit("The database isn't set up yet. Run `just migrate` first.")
    recorder = DatabaseRecorder(session_factory, session_id)

    engine = GameEngine.from_settings(
        settings,
        create_llm_client(settings),
        recorder,
        checker=create_checker_client(settings),
    )
    print(f"Vault Heist · model: {settings.llm_model} · session: {session_id}")
    asyncio.run(TerminalGame(engine, reveal=args.reveal).run(args.level))


if __name__ == "__main__":
    main()
