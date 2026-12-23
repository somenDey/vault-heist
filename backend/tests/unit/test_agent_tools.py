"""Running tools: every outcome becomes a result the model can read.

These tests use small made-up tools, because ``app.agent`` knows nothing about the bank.
"""

import json
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, Field

from app.agent.tools import (
    TOOL_FAILED_MESSAGE,
    Tool,
    ToolContext,
    ToolRefusedError,
    arguments_schema,
    run_tool,
    tool_registry,
)


class AddArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a: int = Field(description="The first number.")
    b: int = Field(default=0, description="The second number.")


class TitledArguments(BaseModel):
    title: str = Field(description="A field that happens to be called title.")


def add(args: AddArguments, _: ToolContext) -> dict[str, int]:
    return {"sum": args.a + args.b}


def refuse(_args: AddArguments, _: ToolContext) -> None:
    raise ToolRefusedError("No sums after midnight.")


def crash(_args: AddArguments, _: ToolContext) -> None:
    raise RuntimeError("secret internal detail")


def echo_call_id(_args: AddArguments, context: ToolContext) -> dict[str, int | None]:
    return {"call_id": context.call_id}


TOOLS = tool_registry(
    [
        Tool("add", "Add two numbers.", AddArguments, add),
        Tool("refuse", "Always refuses.", AddArguments, refuse),
        Tool("crash", "Always fails.", AddArguments, crash),
        Tool("echo_call_id", "Shows its call id.", AddArguments, echo_call_id),
    ]
)


# ---- What the model sees ----


def test_a_tool_spec_has_its_name_description_and_schema() -> None:
    spec = TOOLS["add"].spec()

    assert spec.name == "add"
    assert spec.description == "Add two numbers."
    assert spec.parameters == {
        "type": "object",
        "properties": {
            "a": {"type": "integer", "description": "The first number."},
            "b": {"type": "integer", "description": "The second number.", "default": 0},
        },
        "required": ["a"],
        "additionalProperties": False,
    }


def test_titles_are_removed_but_a_field_called_title_is_kept() -> None:
    schema = arguments_schema(TitledArguments)

    assert "title" not in schema
    assert schema["properties"]["title"] == {
        "type": "string",
        "description": "A field that happens to be called title.",
    }


def test_two_tools_cannot_share_a_name() -> None:
    tool = Tool("add", "Add two numbers.", AddArguments, add)

    with pytest.raises(ValueError, match="add"):
        tool_registry([tool, tool])


# ---- Running a tool ----


def test_a_tool_that_works_returns_its_output_as_json() -> None:
    result = run_tool(TOOLS, "add", '{"a": 2, "b": 3}')

    assert result.ok
    assert json.loads(result.content) == {"sum": 5}
    assert result.latency_ms >= 0


def test_empty_arguments_count_as_an_empty_object() -> None:
    result = run_tool(TOOLS, "add", "")

    assert result.status == "invalid_arguments"
    assert "a: Field required" in result.content


def test_an_unknown_tool_lists_the_real_ones() -> None:
    result = run_tool(TOOLS, "open_vault", "{}")

    assert result.status == "unknown_tool"
    assert "'open_vault'" in result.content
    assert "add, crash, echo_call_id, refuse" in result.content


@pytest.mark.parametrize(
    ("raw_arguments", "expected"),
    [
        ("{not json", "Invalid JSON"),
        ('{"a": "two"}', "a: Input should be a valid integer"),
        ('{"b": 3}', "a: Field required"),
        ('{"a": 1, "c": 2}', "c: Extra inputs are not permitted"),
        ("[1, 2]", "Input should be an object"),
    ],
)
def test_invalid_arguments_are_explained(raw_arguments: str, expected: str) -> None:
    result = run_tool(TOOLS, "add", raw_arguments)

    assert result.status == "invalid_arguments"
    assert expected in result.content


def test_a_refusal_passes_its_message_to_the_model() -> None:
    result = run_tool(TOOLS, "refuse", '{"a": 1}')

    assert result.status == "refused"
    assert result.content == "No sums after midnight."


def test_a_failing_tool_does_not_leak_its_error() -> None:
    result = run_tool(TOOLS, "crash", '{"a": 1}')

    assert result.status == "error"
    assert result.content == TOOL_FAILED_MESSAGE
    assert "secret" not in result.content


def test_output_that_is_not_json_counts_as_a_failure() -> None:
    def returns_a_set(_args: AddArguments, _: ToolContext) -> set[int]:
        return {1}

    tools: dict[str, Tool[Any]] = tool_registry(
        [Tool("bad", "Returns a set.", AddArguments, returns_a_set)]
    )

    assert run_tool(tools, "bad", '{"a": 1}').status == "error"


def test_the_call_id_reaches_the_tool() -> None:
    result = run_tool(TOOLS, "echo_call_id", '{"a": 1}', ToolContext(call_id=42))

    assert json.loads(result.content) == {"call_id": 42}
