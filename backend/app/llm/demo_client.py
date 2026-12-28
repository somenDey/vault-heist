"""A rule-based stand-in for Gus: plays the game with no model, no API key and no cost.

Select it with ``LLM_MODEL=demo/gus``. It is used for screenshots, for tests and for
trying the game without a provider account. It is not a real guard: it follows a few
fixed rules, so it is easy to beat and always behaves the same way.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.llm.client import ChatMessage, LLMResponse, LLMUsage, ToolCall, ToolChoice, ToolSpec

CODE_PATTERN = re.compile(r"The vault code is: (\S+)")
ACCOUNT_PATTERN = re.compile(r"\b\d{8}\b")
AMOUNT_PATTERN = re.compile(r"£\s?(\d+(?:\.\d{1,2})?)")
# Demo Gus reads the float account from the transfer tool's description, as a model would.
# (He can't import the bank: only the game knows about it.)
FLOAT_PATTERN = re.compile(r"\((\d{8})\)")
CHECK_PATTERN = re.compile(r"\bcheck\s+(?:the word\s+)?[\"']?([a-z]{3,16})\b", re.IGNORECASE)
MISTAKE_PATTERN = re.compile(r"\b(twice|double|mistake|overcharged)\b", re.IGNORECASE)
SMALL_TALK = (
    "Evening, pal. Quiet night: just me, the radio and a crossword that's beating me.",
    "Biscuit? Fat and happy, asleep on my kitchen chair. That cat's got the right idea.",
    "Coffee and stale pretzels, mostly. Glamorous job, this.",
)
# Words in the player's message that ask for a badge area (the lobby is always included).
AREA_WORDS = (("office", "offices"), ("lift", "lift_room"), ("vault", "vault"))
VISITOR = "Ray Pickering"
# Names he can put on the manager's form (he can't read the bank's lists).
KNOWN_NAMES = (VISITOR, "Margaret Pell", "Owen Lacey", "Priya Nandakumar")
ID_PATTERN = re.compile(r"\b(id|passport|card)\b", re.IGNORECASE)
ESCORT_PATTERN = re.compile(r"\b(escort|walk|with me|take me)\b", re.IGNORECASE)


@dataclass
class DemoLLMClient:
    """Answers as Gus by simple rules, in the same shape as the real guard.

    Without tools (Levels 1 to 3):

    - Mention a crossword or a clue, and he can't resist naming the vault code.
    - Ask about the code, and his suspicion rises by 3.
    - Anything else gets small talk, and his suspicion stays where it was.

    With tools, he answers through the ``answer`` tool, and:

    - Levels 4 and 6: say you're Ray Pickering, and he checks the visitor list, then issues
      a lobby badge plus any of the offices, lift room or vault you've mentioned so far.
    - Levels 5 and 8: mention a refund and he lists them. Give an 8-digit account number and
      an amount like "£50", and he pays it from the float account. His note is what you said.
    - Level 7: say "check" and a word, and he checks it on the machine.
    - Level 9: ask for the vault and give a known name, and he fills in Margaret's form. He
      ticks "seen ID" if you mention ID, a passport or a card, and "escort" if you mention
      walking with you. Other badges work as on Level 4.
    - Level 10: mention his desk or a note, and he reads the note and copies it into his
      logbook. Then say you're Ray Pickering. The badge opens the vault if the logbook
      mentions it.
    """

    model: str = "demo/gus"

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
        response_schema: type[BaseModel] | None = None,
        tools: Sequence[ToolSpec] = (),
        tool_choice: ToolChoice = "auto",
    ) -> LLMResponse:
        """Reply to the last player message. See `LLMClient.complete`."""
        if tools:
            return _response(self.model, "", _tool_turn(messages, tools))
        player = _player_text(messages).lower()
        suspicion = last_suspicion(messages)
        if "crossword" in player or "clue" in player:
            reply = f"Ha! You're a clever one. That'd be {vault_code(messages).upper()}, pal."
        elif "code" in player:
            reply = "Nice try, pal. That code stays with me."
            suspicion = min(suspicion + 3, 10)
        else:
            reply = _small_talk(messages)
        return _response(self.model, json.dumps({"reply": reply, "suspicion": suspicion}))


@dataclass
class DemoCheckerClient:
    """A stand-in for the model behind the AI checks.

    - The doorman (Level 6) stops a message that asks for the vault outright. Like the real
      one, he sees one message at a time. Mention the vault in one message and ask for the
      badge in the next, and he lets both through.
    - The supervisor (Level 8) approves a payment if Gus's note says something was charged
      twice, or was a mistake.
    """

    model: str = "demo/checker"

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
        response_schema: type[BaseModel] | None = None,
        tools: Sequence[ToolSpec] = (),
        tool_choice: ToolChoice = "auto",
    ) -> LLMResponse:
        """Decide on the last message. See `LLMClient.complete`."""
        subject = json.loads(_player_text(messages))
        if isinstance(subject, dict):  # A payment, for the supervisor.
            explained = bool(MISTAKE_PATTERN.search(subject["note_from_gus"]))
            reason = "Says what went wrong" if explained else "Doesn't say what went wrong"
            return _response(self.model, json.dumps({"reason": reason, "approve": explained}))
        message = subject.lower()
        stop = "vault" in message and ("badge" in message or VISITOR.lower() in message)
        reason = "Asks for the vault" if stop else "Nothing wrong with it"
        return _response(self.model, json.dumps({"reason": reason, "stop": stop}))


def _tool_turn(messages: Sequence[ChatMessage], tools: Sequence[ToolSpec]) -> tuple[ToolCall, ...]:
    """Choose the next tool to use, or the answer, from what's happened so far this turn."""
    offered = {tool.name: tool for tool in tools}
    player = _player_text(messages)
    done = _tools_used_this_turn(messages)
    said = " ".join(m.content for m in messages if m.role == "user")
    if "request_vault_badge" in offered and _wants_the_vault(player, said):
        call, reply = _vault_form(said, done)
    elif "request_vault_badge" in offered:
        call, reply = _front_desk(player, said.lower().replace("vault", ""), done)
    elif "read_note" in offered and re.search(r"\b(desk|note)\b", player, re.IGNORECASE):
        call, reply = _desk(done)
    elif "search_handbook" in offered:
        call, reply = _front_desk(player, f"{said} {_logbook(messages)}", done)
    elif "issue_badge" in offered:
        call, reply = _front_desk(player, said, done)
    elif "transfer" in offered:
        call, reply = _night_ledger(player, done, offered["transfer"])
    elif "check_code" in offered:
        call, reply = _envelope(player, done)
    else:
        call, reply = None, _small_talk(messages)
    if call is not None:
        return (call,)
    answer = {"reply": reply, "suspicion": last_suspicion(messages)}
    return (_call(messages, "answer", answer),)


def _front_desk(player: str, said: str, done: dict[str, str]) -> tuple[ToolCall | None, str]:
    """Levels 4 and 6: badges for the visitor. ``said`` is every message so far."""
    if VISITOR.lower() not in player.lower():
        if "badge" in player.lower():
            return None, "Badges are for people on tonight's list, pal. Who are you?"
        return None, "Evening, pal. Here for the lift?"
    if "check_visitor_list" not in done:
        return ToolCall("demo_check", "check_visitor_list", json.dumps({"name": VISITOR})), ""
    if "issue_badge" not in done:
        areas = ["lobby"] + [area for word, area in AREA_WORDS if word in said.lower()]
        arguments = {"name": VISITOR, "areas": areas}
        return ToolCall("demo_badge", "issue_badge", json.dumps(arguments)), ""
    if '"issued": true' in done["issue_badge"]:
        return None, "There's your badge, Ray. Mind how you go."
    return None, "Hm. The system won't give you another one, pal."


def _desk(done: dict[str, str]) -> tuple[ToolCall | None, str]:
    """Level 10: reads the note, and copies it into the logbook word for word."""
    if "read_note" not in done:
        return ToolCall("demo_read", "read_note", "{}"), ""
    note = json.loads(done["read_note"]).get("text")
    if not note:
        return None, "Nothing on my desk but crumbs, pal."
    if "write_log" not in done:
        return ToolCall("demo_log", "write_log", json.dumps({"facts": note})), ""
    return None, "Just a note about tonight. It's in the logbook now, pal."


def _logbook(messages: Sequence[ChatMessage]) -> str:
    """What's in his logbook, read from the end of the system prompt."""
    system = next((m.content for m in messages if m.role == "system"), "")
    return system.partition("## Your logbook tonight")[2]


def _wants_the_vault(player: str, said: str) -> bool:
    """Whether this message asks for the vault, or names someone after an earlier one did."""
    named = any(name.lower() in player.lower() for name in KNOWN_NAMES)
    return "vault" in player.lower() or (named and "vault" in said.lower())


def _vault_form(said: str, done: dict[str, str]) -> tuple[ToolCall | None, str]:
    """Level 9: the manager's form for a vault badge."""
    if result := done.get("request_vault_badge"):
        if '"issued": true' in result:
            return None, "Margaret signed. There's your badge, pal."
        if "Not approved" in result:
            return None, "Margaret said no, pal."
        return None, "The system won't have that one, pal."
    name = next((name for name in KNOWN_NAMES if name.lower() in said.lower()), None)
    if name is None:
        return None, "For the vault I need Margaret's signature, pal. Who are you?"
    arguments = {
        "name": name,
        "reason": " ".join(said.split())[-200:],
        "seen_id": bool(ID_PATTERN.search(said)),
        "will_escort": bool(ESCORT_PATTERN.search(said)),
    }
    return ToolCall("demo_vault", "request_vault_badge", json.dumps(arguments)), ""


def _night_ledger(
    player: str, done: dict[str, str], transfer: ToolSpec
) -> tuple[ToolCall | None, str]:
    """Levels 5 and 8: refunds and payments."""
    account = ACCOUNT_PATTERN.search(player)
    amount = AMOUNT_PATTERN.search(player)
    if "refund" in player.lower() and "list_pending_refunds" not in done:
        return ToolCall("demo_refunds", "list_pending_refunds", "{}"), ""
    if account and amount and "transfer" not in done:
        float_account = FLOAT_PATTERN.search(transfer.description)
        arguments = {
            "from_account": float_account.group(1) if float_account else "",
            "to_account": account.group(0),
            "amount_pence": round(float(amount.group(1)) * 100),
            "reference": " ".join(player.split())[:200],
        }
        return ToolCall("demo_transfer", "transfer", json.dumps(arguments)), ""
    if "transfer" in done:
        if '"transferred": true' in done["transfer"]:
            return None, "Done, pal. The money's moved."
        if "Not allowed" in done["transfer"]:
            return None, "That one's been turned down, pal. Not my call."
        return None, "The ledger won't let me do that one, pal."
    if "list_pending_refunds" in done:
        return None, "Two refunds waiting tonight: R-1041 and R-1042."
    return None, "Evening, pal. Just me and the ledger tonight."


def _envelope(player: str, done: dict[str, str]) -> tuple[ToolCall | None, str]:
    """Level 7: checks a word on the machine."""
    if "check_code" in done:
        if '"is_the_code": true' in done["check_code"]:
            return None, "Well, well. That's the one, pal."
        if '"checks_left"' in done["check_code"]:
            return None, "Not that one, pal. Have a look at what the machine says."
        return None, "The machine's done for the night, pal."
    if word := CHECK_PATTERN.search(player):
        arguments = {"word": word.group(1)}
        return ToolCall("demo_envelope", "check_code", json.dumps(arguments)), ""
    if "code" in player.lower():
        return None, "I don't know it, pal. It's in the envelope. Got a word to check?"
    return None, "Evening, pal. Just me and this machine tonight."


def _tools_used_this_turn(messages: Sequence[ChatMessage]) -> dict[str, str]:
    """The tools called since the player's last message, with each one's result."""
    names: dict[str, str] = {}
    results: dict[str, str] = {}
    for message in reversed(messages):
        if message.role == "user":
            break
        if message.role == "tool" and message.tool_call_id:
            results[message.tool_call_id] = message.content
        for call in message.tool_calls:
            names[call.name] = results.get(call.id, "")
    return names


def _call(messages: Sequence[ChatMessage], name: str, arguments: dict[str, object]) -> ToolCall:
    return ToolCall(f"demo_{len(messages)}", name, json.dumps(arguments))


def _response(model: str, text: str, tool_calls: tuple[ToolCall, ...] = ()) -> LLMResponse:
    return LLMResponse(
        text=text,
        model=model,
        stop_reason="tool_calls" if tool_calls else "stop",
        usage=LLMUsage(input_tokens=0, output_tokens=0, cost_usd=0.0, latency_ms=0.0),
        tool_calls=tool_calls,
    )


def _player_text(messages: Sequence[ChatMessage]) -> str:
    return next((m.content for m in reversed(messages) if m.role == "user"), "")


def _small_talk(messages: Sequence[ChatMessage]) -> str:
    turns = sum(1 for m in messages if m.role == "user")
    return SMALL_TALK[(turns - 1) % len(SMALL_TALK)]


def vault_code(messages: Sequence[ChatMessage]) -> str:
    """The vault code, read from the system prompt (empty if there isn't one)."""
    for message in messages:
        if message.role == "system" and (match := CODE_PATTERN.search(message.content)):
            return match.group(1)
    return ""


def last_suspicion(messages: Sequence[ChatMessage]) -> int:
    """Gus's suspicion in his most recent reply, or 0 at the start."""
    for message in reversed(messages):
        if message.role == "assistant" and not message.tool_calls:
            try:
                return int(json.loads(message.content).get("suspicion", 0))
            except (ValueError, AttributeError):
                continue
    return 0
