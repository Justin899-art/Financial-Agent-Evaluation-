"""ClaudeAgent response handling, with a fake client (no network, no SDK)."""
from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace

from agent.financial_agent import ANSWER_SCHEMA, ClaudeAgent
from agent.schemas import Task


def task():
    return Task(
        id="is-001", category="income_statement", metric="gross_profit",
        prompt="What is gross profit?",
        inputs={"revenue": Decimal("150"), "cost_of_goods_sold": Decimal("50")},
        expected_answer=Decimal("100.00"), tolerance=Decimal("0.01"),
    )


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def agent_returning(text=None, stop_reason="end_turn", stop_details=None):
    content = [] if text is None else [SimpleNamespace(type="text", text=text)]
    messages = FakeMessages(SimpleNamespace(
        stop_reason=stop_reason, stop_details=stop_details,
        content=content, model="claude-opus-5-5",
    ))
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return ClaudeAgent(client=client), messages


def test_parses_structured_answer_and_sends_expected_request():
    agent, messages = agent_returning(json.dumps({"explanation": "150-50", "answer": "100.00"}))
    response = agent.run(task())

    assert response.answer == Decimal("100.00")
    assert response.error is None and response.served_by == "claude-opus-5-5"

    sent = messages.kwargs
    assert sent["model"] == "claude-opus-5-5"
    assert sent["messages"] == [{"role": "user", "content": "What is gross profit?"}]
    assert sent["output_config"]["format"]["schema"] == ANSWER_SCHEMA
    assert sent["fallbacks"] == "default"


def test_refusal_is_reported_as_error():
    agent, _ = agent_returning(
        stop_reason="refusal", stop_details=SimpleNamespace(category="cyber")
    )
    assert agent.run(task()).error == "refusal (cyber)"


def test_truncated_output_is_reported_as_error():
    agent, _ = agent_returning(text='{"answer": "1', stop_reason="max_tokens")
    assert agent.run(task()).error == "ran out of output tokens"


def test_formatted_numbers_are_rejected_not_guessed():
    # "$1,000" must fail: silently stripping symbols would hide format errors.
    agent, _ = agent_returning(json.dumps({"explanation": "", "answer": "$1,000"}))
    response = agent.run(task())
    assert response.answer is None
    assert response.error.startswith("unparseable answer")


def test_missing_text_block_is_an_error():
    agent, _ = agent_returning(text=None)
    assert agent.run(task()).error == "no text in response"
