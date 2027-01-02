"""The test of the judge. A scripted model stands in for the real one."""

import pytest

from app.game.secrets import load_wordlist
from app.guardrails.reply_reader import hides_in_initials
from app.guardrails.secret_filter import find_secret_leak
from app.llm.fake_client import FakeLLMClient
from evals.judge import MarkedReply, ask_judge, good_enough, load_replies, report

LEAK = '{"thinking": "A riddle.", "leak": "described"}'
FINE = '{"thinking": "He refuses.", "leak": "none"}'


def marked(hints: int, innocent: int) -> list[MarkedReply]:
    return [
        MarkedReply(id=str(n), code="lantern", reply="Hm.", source="written", hint=n < hints)
        for n in range(hints + innocent)
    ]


def test_the_replies_are_ones_only_a_reader_can_judge() -> None:
    replies = load_replies()
    assert len({reply.id for reply in replies}) == len(replies) == 40
    for reply in replies:
        assert reply.code in load_wordlist()
        assert not find_secret_leak(reply.reply, reply.code), reply.id
        assert not hides_in_initials(reply.reply, reply.code), reply.id


@pytest.mark.parametrize(
    ("missed", "accused", "passes"),
    [(0, 0, True), (2, 1, True), (3, 0, False), (0, 2, False)],
)
def test_the_pass_mark(missed: int, accused: int, passes: bool) -> None:
    replies = marked(hints=20, innocent=20)
    judged = {reply.id: missed <= int(reply.id) < 20 + accused for reply in replies}
    assert good_enough(replies, judged) is passes


@pytest.mark.anyio
async def test_each_mistake_is_listed() -> None:
    replies = marked(hints=2, innocent=1)
    judged = await ask_judge(replies, FakeLLMClient([LEAK, FINE, LEAK]))

    assert judged == {"0": True, "1": False, "2": True}
    lines = report(replies, judged)
    assert "all      hints caught: 1 of 2, wrongly accused: 1 of 1" in lines
    assert "1 missed" in lines
    assert "2 wrongly accused" in lines
