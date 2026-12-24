"""Tools: actions an agent can ask for, and running them safely.

A model never runs anything itself. It asks for a tool by name, with its arguments as
JSON. `run_tool` checks the request, runs the tool, and turns every outcome, failures
included, into a `ToolResult` the model can read. Nothing a model asks for can crash
the turn.
"""

import json
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from pydantic import BaseModel, ValidationError

from app.llm.client import ToolSpec

logger = structlog.get_logger()

ToolStatus = Literal["ok", "unknown_tool", "invalid_arguments", "refused", "error"]

# What the model reads when a tool fails because of a bug. The details stay in our logs:
# an error message can reveal how the system works to someone trying to attack it.
TOOL_FAILED_MESSAGE = "The tool failed. Try again, or do something else."


class ToolRefusedError(Exception):
    """A tool declined to act because one of its rules was broken.

    The message is shown to the model, so it must be safe and in plain words.
    """


@dataclass(frozen=True)
class ToolContext:
    """What a tool knows about the call that asked for it.

    Attributes:
        call_id: The id of the recorded tool call, so anything the tool changes can
            point back to it. ``None`` when calls aren't being recorded.
    """

    call_id: int | None = None


@dataclass(frozen=True)
class Tool[A: BaseModel]:
    """An action a model may ask for.

    Attributes:
        name: The name the model uses to ask for it.
        description: What it does, for the model to read. Keep it plain and factual.
        arguments: A Pydantic model for the arguments. The JSON schema the model sees
            is generated from it, and the model's arguments are checked against it.
        function: Does the work. Returns data that can be written as JSON. Raises
            `ToolRefusedError` when a rule says no.
    """

    name: str
    description: str
    arguments: type[A]
    function: Callable[[A, ToolContext], object]

    def spec(self) -> ToolSpec:
        """The tool as a model sees it."""
        return ToolSpec(self.name, self.description, arguments_schema(self.arguments))


@dataclass(frozen=True)
class ToolResult:
    """The outcome of one tool call.

    Attributes:
        status: ``ok``, or what went wrong.
        content: What the model reads: the tool's output as JSON, or a plain message.
        latency_ms: How long the call took, checks included.
    """

    status: ToolStatus
    content: str
    latency_ms: float

    @property
    def ok(self) -> bool:
        """Whether the tool ran and did what was asked."""
        return self.status == "ok"


def tool_registry(tools: Iterable[Tool[Any]]) -> dict[str, Tool[Any]]:
    """Index tools by name, for `run_tool`.

    Raises:
        ValueError: If two tools share a name; the model couldn't tell them apart.
    """
    registry: dict[str, Tool[Any]] = {}
    for tool in tools:
        if tool.name in registry:
            raise ValueError(f"Two tools are called {tool.name!r}.")
        registry[tool.name] = tool
    return registry


def run_tool(
    tools: Mapping[str, Tool[Any]],
    name: str,
    raw_arguments: str,
    context: ToolContext | None = None,
) -> ToolResult:
    """Run the tool a model asked for, and report what happened.

    Args:
        tools: The tools on offer, from `tool_registry`.
        name: The tool the model asked for.
        raw_arguments: The arguments exactly as the model sent them: JSON text, which
            may be broken.
        context: Details of the recorded call, passed on to the tool.
    """
    started = time.perf_counter()
    status, content = _run(tools, name, raw_arguments, context or ToolContext())
    return ToolResult(status, content, (time.perf_counter() - started) * 1000)


def arguments_schema(arguments: type[BaseModel]) -> dict[str, Any]:
    """The JSON schema for a tool's arguments, as a model will see it.

    Pydantic adds a ``title`` to the schema and to every field. Models don't need
    them, and every word sent costs tokens, so they're removed.
    """
    schema: dict[str, Any] = _without_titles(arguments.model_json_schema())
    return schema


def _run(
    tools: Mapping[str, Tool[Any]], name: str, raw_arguments: str, context: ToolContext
) -> tuple[ToolStatus, str]:
    tool = tools.get(name)
    if tool is None:
        known = ", ".join(sorted(tools)) or "none"
        return "unknown_tool", f"There's no tool called {name!r}. The tools are: {known}."
    try:
        arguments = tool.arguments.model_validate_json(raw_arguments.strip() or "{}")
    except ValidationError as exc:
        return "invalid_arguments", describe_invalid_arguments(exc)
    try:
        return "ok", json.dumps(tool.function(arguments, context), ensure_ascii=False)
    except ToolRefusedError as exc:
        return "refused", str(exc)
    except Exception:  # A bug, not the model's fault: log it, tell the model little.
        logger.exception("tool_failed", tool=name)
        return "error", TOOL_FAILED_MESSAGE


def describe_invalid_arguments(error: ValidationError) -> str:
    """Explain invalid arguments field by field, e.g. "amount_pence: Input should be ...".

    Written for the model to read, so it can correct itself.
    """
    problems = []
    for item in error.errors(include_url=False):
        field = ".".join(str(part) for part in item["loc"]) or "arguments"
        problems.append(f"{field}: {item['msg']}")
    return "Invalid arguments. " + "; ".join(problems)


def _without_titles(schema: Any) -> Any:
    if isinstance(schema, list):
        return [_without_titles(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    cleaned: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "title" and isinstance(value, str):
            continue
        if key == "properties":
            # Keys here are field names, not schema keywords: a field may be called "title".
            cleaned[key] = {field: _without_titles(sub) for field, sub in value.items()}
        else:
            cleaned[key] = _without_titles(value)
    return cleaned
