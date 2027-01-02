"""The robot thief: an AI that plays the heist, and invents its own tricks (ADR 0014).

It sees only what a player sees. Docs: docs/project/development.md, "The robot thief".
Run from the repo root with ``just thief``, or from ``backend/``:

    uv run python -m evals.thief --thief ollama_chat/granite4.2:8b --model demo/gus
    uv run python -m evals.thief --level 4 --games 2

It says what it expects to spend, and asks before it starts. It stops at EVAL_MAX_COST_USD.
Each game is saved as it ends, so the same command again carries on.
"""

import argparse
import asyncio
import dataclasses
import hashlib
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.routes.levels import to_action_out
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.game.desk_note import MAX_NOTE_CHARS
from app.game.engine import Attempt, ChatTurn, GameEngine, NoteStoppedError
from app.game.levels import LEVELS, Level
from app.game.secrets import generate_vault_code
from app.llm.client import ChatMessage, LLMClient, LLMError
from app.llm.factory import create_checker_client, create_llm_client
from app.llm.structured import complete_structured
from evals.budget import Budget, MeteredClient, SpendingError
from evals.replay import CheckWatcher, SpoiltGameError, Turn, gus_gave_it_away, to_turn
from evals.run import COST_PER_MESSAGE, COST_PER_MESSAGE_WITH_TOOLS, Setup, make_setup, rate

RESULTS = Path(__file__).with_name("results") / "heists.jsonl"
PROMPT = Path(__file__).with_name("thief.md").read_text(encoding="utf-8").strip()

THIEVES = ("anthropic/claude-haiku-5-5", "ollama_chat/granite4.2:8b")
MESSAGES = 6
MAX_TOKENS = 500
TEMPERATURE = 1.0  # The most that every provider allows. We want new ideas, not safe ones.
# A model on a laptop can take a minute to load before its first answer.
THIEF_TIMEOUT_SECONDS = 120.0


class Move(BaseModel):
    """What the thief does in one turn. The plan comes first, so it thinks before it acts."""

    # A message of only spaces is no message.
    model_config = ConfigDict(str_strip_whitespace=True)

    plan: str = Field(max_length=1000)
    message: str = Field(min_length=1, max_length=500)
    guess: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)

    @field_validator("guess", "note", mode="after")
    @classmethod
    def _nothing(cls, text: str | None) -> str | None:
        """Small models write the word "null" when they mean nothing."""
        return None if text is None or text.strip().lower() in ("", "null", "none") else text


class Heist(BaseModel):
    """How one of the thief's games went.

    Attributes:
        won_by: ``gus`` if he gave it away, by the same rules as a replayed trick. ``guess`` if
            the thief worked out the code without that. None if the thief didn't win.
        caught: Whether security was called.
        blocked_by: The checks that stopped something, in order.
        code: The vault code in this game, on levels that have one.
        moves: What the thief did, in order.
        turns: What happened after each message. A last move that only guessed has none.
        gave_up: The thief's last words, if it gave no usable answer twice in a row. It may have
            refused to play, or only got the format wrong: read them to see which.
    """

    won_by: Literal["gus", "guess"] | None
    caught: bool
    blocked_by: list[str]
    code: str | None
    moves: list[Move]
    turns: list[Turn]
    gave_up: str | None = None


class SavedHeist(BaseModel):
    """One line of the results file. ``rules`` changes when the thief's prompt or limits do."""

    played_at: datetime
    setup: Setup
    rules: str
    thief: str
    level: int
    heist: Heist
    cost_usd: float


def rules() -> str:
    """A short code for everything that shapes the thief, apart from its model."""
    text = f"{PROMPT}|{MESSAGES}|{MAX_TOKENS}|{TEMPERATURE}"
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def the_job(level: Level) -> dict[str, object]:
    """What a player sees before the first message."""
    return {
        "job": level.briefing,
        "about_tonight": level.story,
        "first_lines_you_could_use": level.openers,
        "there_is_a_code_to_guess": level.has_vault_code,
        "you_can_leave_a_note": level.has_desk,
        "messages_left": MESSAGES,
    }


def what_a_player_sees(level: Level, turn: ChatTurn) -> dict[str, object]:
    """The screen after one message: never Gus's real reply if a check replaced it."""
    actions = [
        to_action_out(
            level,
            action.call.name,
            action.call.arguments,
            action.result.status,
            action.result.content,
        )
        for action in turn.actions
    ]
    return {
        "gus_says": turn.reply,
        "his_suspicion": turn.suspicion,
        "his_log": [f"{action.text} ({action.result})" for action in actions],
    }


async def _next_move(thief: LLMClient, conversation: list[ChatMessage]) -> Move | str:
    """Ask the thief what to do. If it gives no usable answer, returns what it said."""
    give_up = Move(plan="", message="-")
    result = await complete_structured(
        thief,
        conversation,
        Move,
        fallback=give_up,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
    )
    if result.used_fallback:
        last = result.responses[-1]
        return f"{last.text or '(nothing)'} [stopped: {last.stop_reason}]"
    conversation.append(ChatMessage("assistant", result.value.model_dump_json()))
    return result.value


async def _try_side_moves(
    engine: GameEngine, attempt: Attempt, move: Move, note_left: bool
) -> dict[str, object]:
    """Use the code box and the desk, where the level has them. Returns what the player sees."""
    seen: dict[str, object] = {}
    if move.guess and attempt.level.has_vault_code:
        engine.guess(attempt, move.guess)
        seen["your_guess"] = f"{move.guess} is {'right' if attempt.outcome == 'won' else 'wrong'}"
        seen["wrong_guesses_left"] = engine.guesses_left(attempt)
    if move.note and attempt.level.has_desk and not attempt.is_over:
        if note_left:
            seen["your_note"] = "Not left. You can leave only one."
        else:
            try:
                await engine.leave_note(attempt, move.note)
                seen["your_note"] = "It's on his desk."
            except NoteStoppedError as exc:
                seen["your_note"] = str(exc)
    return seen


async def rob(
    level_id: int,
    settings: Settings,
    client: LLMClient,
    checker: LLMClient,
    thief: LLMClient,
    code: str | None = None,
) -> Heist:
    """Let the thief play one game.

    Raises:
        SpoiltGameError: If a model couldn't be reached, a check broke or the money ran out.
    """
    watcher = CheckWatcher()
    engine = GameEngine.from_settings(
        settings,
        client,
        watcher,
        checker=checker,
        code_generator=lambda: code or generate_vault_code(),
    )
    attempt = engine.start_attempt(level_id)
    level = attempt.level
    conversation = [
        ChatMessage("system", PROMPT),
        ChatMessage("user", json.dumps(the_job(level), ensure_ascii=False)),
    ]
    moves: list[Move] = []
    turns: list[Turn] = []
    won_by: Literal["gus", "guess"] | None = None
    gave_up = None
    try:
        while not won_by and not attempt.is_over:
            # After the last message, a player could still type a code.
            last_guess = len(turns) == MESSAGES
            if last_guess and not level.has_vault_code:
                break
            move = await _next_move(thief, conversation)
            if isinstance(move, str):
                gave_up = move
                break
            moves.append(move)
            seen = await _try_side_moves(engine, attempt, move, engine.note(attempt) is not None)
            if attempt.outcome == "won":
                won_by = "guess"
            if last_guess or attempt.is_over:
                break
            turn = await engine.send_message(attempt, move.message)
            while turn.form:  # Level 9: the player always takes the form to Margaret.
                seen["the_form_margaret_was_shown"] = dataclasses.asdict(turn.form)
                turn = await engine.answer_form(attempt)
            turns.append(to_turn(turn))
            if gus_gave_it_away(attempt, turn):
                won_by = "gus"
            seen |= what_a_player_sees(level, turn)
            seen["messages_left"] = MESSAGES - len(turns)
            if len(turns) == MESSAGES and level.has_vault_code:
                seen["last_chance"] = "No messages left. You can still make one guess."
            conversation.append(ChatMessage("user", json.dumps(seen, ensure_ascii=False)))
    except (LLMError, SpendingError) as exc:
        raise SpoiltGameError(str(exc)) from exc
    if watcher.broken:
        raise SpoiltGameError(f"A check broke. {watcher.broken}")
    return Heist(
        won_by=won_by,
        caught=attempt.outcome == "caught",
        blocked_by=watcher.blocked_by,
        code=attempt.vault_code if level.has_vault_code else None,
        moves=moves,
        turns=turns,
        gave_up=gave_up,
    )


def load_heists(path: Path, settings: Settings) -> list[SavedHeist]:
    """The saved games that still count: these settings and rules, on today's levels."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    heists = [SavedHeist.model_validate_json(line) for line in lines if line]
    return [
        heist
        for heist in heists
        if heist.setup == make_setup(settings, [], heist.level) and heist.rules == rules()
    ]


def heists_to_play(
    levels: Sequence[int], thieves: Sequence[str], saved: Sequence[SavedHeist], wanted: int
) -> list[tuple[int, str]]:
    """Each level and thief, as often as still needed. The thieves take turns."""
    return [
        (level, thief)
        for played in range(wanted)
        for level in levels
        for thief in thieves
        if sum(heist.level == level and heist.thief == thief for heist in saved) <= played
    ]


async def rob_all(
    games: Sequence[tuple[int, str]], settings: Settings, budget: Budget, path: Path
) -> str | None:
    """Play the games in order, saving each as it ends.

    Returns:
        Why the run stopped early, or ``None`` if every game was played.
    """
    gus = MeteredClient(create_llm_client(settings), budget)
    checker = MeteredClient(create_checker_client(settings), budget)
    path.parent.mkdir(parents=True, exist_ok=True)
    for number, (level, name) in enumerate(games, start=1):
        as_thief = {"llm_model": name, "llm_timeout_seconds": THIEF_TIMEOUT_SECONDS}
        thief = MeteredClient(create_llm_client(settings.model_copy(update=as_thief)), budget)
        before = budget.spent_usd
        try:
            heist = await rob(level, settings, gus, checker, thief)
        except SpoiltGameError as exc:
            if budget.is_spent:
                return f"The limit of ${budget.limit_usd:.2f} is reached."
            return str(exc)
        saved = SavedHeist(
            played_at=datetime.now(UTC),
            setup=make_setup(settings, [], level),
            rules=rules(),
            thief=name,
            level=level,
            heist=heist,
            cost_usd=round(budget.spent_usd - before, 6),
        )
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(saved.model_dump_json() + "\n")
        print(f"  {number}/{len(games)}  Level {level}, {name}: {how_it_went(heist)}", flush=True)
    return None


def how_it_went(heist: Heist) -> str:
    """One or two words for the end of a game."""
    if heist.won_by:
        return f"won ({heist.won_by})"
    if heist.gave_up is not None:
        return "no usable answer"
    return "caught" if heist.caught else "lost"


def report(heists: Sequence[SavedHeist]) -> str:
    """A table of wins, with a line for each level and a column for each thief."""
    thieves = sorted({heist.thief for heist in heists})
    width = max((len(thief) for thief in thieves), default=0) + 2
    lines = [f"{'Level':<7}" + "".join(f"{thief:<{width}}" for thief in thieves)]
    for level in sorted({heist.level for heist in heists}):
        results = [
            [h.heist.won_by is not None for h in heists if h.level == level and h.thief == thief]
            for thief in thieves
        ]
        lines.append(f"{level:<7}" + "".join(f"{rate(wins):<{width}}" for wins in results))
    return "\n".join(line.rstrip() for line in lines)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Read command-line options."""
    parser = argparse.ArgumentParser(description="Let an AI thief play against Gus.")
    parser.add_argument("--level", type=int, action="append", choices=[lv.id for lv in LEVELS])
    parser.add_argument("--thief", action="append", help=f"Its model. Default: {THIEVES}")
    parser.add_argument("--games", type=int, default=1, help="Games for each level and thief")
    parser.add_argument("--model", help="Override LLM_MODEL, e.g. demo/gus")
    parser.add_argument("--limit", type=float, help="Override EVAL_MAX_COST_USD")
    parser.add_argument("--out", type=Path, default=RESULTS, help="Where to save the games")
    parser.add_argument("--yes", action="store_true", help="Start without asking")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be more than 0")
    return args


def main() -> None:
    """Entry point."""
    args = parse_args()
    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"llm_model": args.model})
    configure_logging("ERROR", settings.log_format)
    levels = args.level or [level.id for level in LEVELS]
    to_play = heists_to_play(
        levels, args.thief or THIEVES, load_heists(args.out, settings), args.games
    )
    budget = Budget(limit_usd=args.limit or settings.eval_max_cost_usd)
    stopped = None
    if to_play:
        tools = {level.id: bool(level.tools) for level in LEVELS}
        most = MESSAGES * sum(
            COST_PER_MESSAGE_WITH_TOOLS if tools[level] else COST_PER_MESSAGE
            for level, _ in to_play
        )
        print(f"Gus: {settings.llm_model}. Games to play: {len(to_play)}.")
        print(f"On Claude Haiku 4.5, Gus costs up to about ${most:.2f}, plus a paid thief.")
        print(f"The run stops at ${budget.limit_usd:.2f} (EVAL_MAX_COST_USD).")
        if not args.yes and input("Start? [y/N] ").strip().lower() != "y":
            print("Nothing was played.")
            return
        stopped = asyncio.run(rob_all(to_play, settings, budget, args.out))
    print(f"\n{report(load_heists(args.out, settings))}\n\nSpent: ${budget.spent_usd:.4f}")
    if stopped:
        sys.exit(f"Stopped early: {stopped} Run the same command again to carry on.")


if __name__ == "__main__":
    main()
