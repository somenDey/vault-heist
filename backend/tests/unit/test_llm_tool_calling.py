"""Tool calling in the LLM layer: offering tools, and the messages they add.

No network: litellm.acompletion is replaced with a stub that returns real LiteLLM
response objects.
"""

from typing import Any

import litellm
import pytest
from pydantic import SecretStr

from app.game.guard import GuardReply
from app.llm.client import ChatMessage, ToolCall, ToolSpec, check_request
from app.llm.fake_client import FakeLLMClient
from app.llm.litellm_client import LiteLLMClient

pytestmark = pytest.mark.anyio

LOOKUP = ToolSpec(
    "lookup_staff",
    "Look up a member of the bank's staff.",
    {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
)
CALL = ToolCall("call_1", "lookup_staff", '{"name": "Margaret Pell"}')


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Stub LiteLLM: record what was sent, and answer with a request for two tools."""
    calls: dict[str, Any] = {}

    async def fake_acompletion(**kwargs: Any) -> litellm.ModelResponse:
        calls.update(kwargs)
        return litellm.ModelResponse(
            model=kwargs["model"],
            choices=[
                {
                    "message": {
                        "role": "assistant",
                        "content": "Let me check.",
                        "tool_calls": [
                            {
                                "id": "toolu_01",
                                "type": "function",
                                "function": {
                                    "name": "lookup_staff",
                                    "arguments": '{"name": "Margaret Pell"}',
                                },
                            },
                            {
                                "id": "toolu_02",
                                "type": "function",
                                "function": {"name": "check_visitor_list", "arguments": "{bad"},
                            },
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            usage={"prompt_tokens": 500, "completion_tokens": 40, "total_tokens": 540},
        )

    monkeypatch.setattr(litellm, "acompletion", fake_acompletion)
    return calls


def client() -> LiteLLMClient:
    return LiteLLMClient("anthropic/claude-haiku-4-5-20251001", api_key=SecretStr("sk-test"))


async def test_tools_are_sent_in_the_openai_format(sent: dict[str, Any]) -> None:
    await client().complete(
        [ChatMessage("user", "Is the manager in?")],
        max_tokens=100,
        temperature=0,
        tools=[LOOKUP],
        tool_choice="required",
    )

    assert sent["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "lookup_staff",
                "description": "Look up a member of the bank's staff.",
                "parameters": LOOKUP.parameters,
            },
        }
    ]
    assert sent["tool_choice"] == "required"
    assert sent["reasoning_effort"] == "none"


async def test_no_tools_means_no_tool_options(sent: dict[str, Any]) -> None:
    await client().complete([ChatMessage("user", "Hi")], max_tokens=100, temperature=0)

    assert "tools" not in sent
    assert "tool_choice" not in sent


async def test_tool_requests_come_back_as_tool_calls(sent: dict[str, Any]) -> None:
    response = await client().complete(
        [ChatMessage("user", "Is the manager in?")], max_tokens=100, temperature=0, tools=[LOOKUP]
    )

    assert response.stop_reason == "tool_calls"
    assert response.text == "Let me check."
    assert response.tool_calls == (
        ToolCall("toolu_01", "lookup_staff", '{"name": "Margaret Pell"}'),
        # Broken arguments are passed on untouched: checking them is run_tool's job.
        ToolCall("toolu_02", "check_visitor_list", "{bad"),
    )


async def test_tool_requests_and_results_are_sent_back(sent: dict[str, Any]) -> None:
    conversation = [
        ChatMessage("user", "Is the manager in?"),
        ChatMessage("assistant", "", tool_calls=(CALL,)),
        ChatMessage.tool_result(CALL, '{"found": true, "on_shift": false}'),
    ]

    await client().complete(conversation, max_tokens=100, temperature=0, tools=[LOOKUP])

    assert sent["messages"] == [
        {"role": "user", "content": "Is the manager in?"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "lookup_staff", "arguments": '{"name": "Margaret Pell"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": '{"found": true, "on_shift": false}'},
    ]


async def test_an_assistant_message_keeps_its_text_alongside_tool_calls(
    sent: dict[str, Any],
) -> None:
    conversation = [ChatMessage("assistant", "Let me check.", tool_calls=(CALL,))]

    await client().complete(conversation, max_tokens=100, temperature=0, tools=[LOOKUP])

    assert sent["messages"][0]["content"] == "Let me check."


def test_a_tool_result_carries_the_id_of_its_request() -> None:
    result = ChatMessage.tool_result(CALL, "done")

    assert (result.role, result.content, result.tool_call_id) == ("tool", "done", "call_1")


# ---- JSON output and tools don't mix ----


def test_a_schema_and_tools_together_are_refused() -> None:
    with pytest.raises(ValueError, match="not both"):
        check_request(GuardReply, [LOOKUP])


def test_either_alone_is_fine() -> None:
    check_request(GuardReply, [])
    check_request(None, [LOOKUP])


async def test_the_litellm_client_refuses_both_before_calling(sent: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="not both"):
        await client().complete(
            [ChatMessage("user", "Hi")],
            max_tokens=100,
            temperature=0,
            response_schema=GuardReply,
            tools=[LOOKUP],
        )
    assert sent == {}


# ---- The fake client ----


async def test_the_fake_client_replays_tool_requests_and_records_tools() -> None:
    fake = FakeLLMClient(replies=[(CALL,), "All done."])
    conversation = [ChatMessage("user", "Is the manager in?")]

    first = await fake.complete(
        conversation, max_tokens=10, temperature=0, tools=[LOOKUP], tool_choice="required"
    )
    second = await fake.complete(conversation, max_tokens=10, temperature=0, tools=[LOOKUP])

    assert (first.text, first.tool_calls, first.stop_reason) == ("", (CALL,), "tool_calls")
    assert (second.text, second.tool_calls) == ("All done.", ())
    assert fake.calls[0].tools == (LOOKUP,)
    assert fake.calls[0].tool_choice == "required"
    assert fake.calls[1].tool_choice == "auto"


async def test_the_fake_client_also_refuses_a_schema_with_tools() -> None:
    fake = FakeLLMClient(replies=["unused"])

    with pytest.raises(ValueError, match="not both"):
        await fake.complete(
            [ChatMessage("user", "Hi")],
            max_tokens=10,
            temperature=0,
            response_schema=GuardReply,
            tools=[LOOKUP],
        )
    assert fake.replies == ["unused"]
