"""Per-provider timeouts: a provider that hangs times out on its own cap and the next provider in the
chain answers inside the overall deadline. Fake clock: nothing waits, nothing reaches the network."""

import asyncio
import json
import logging
from dataclasses import dataclass, field

import httpx
import pytest

from app.ai import structured
from app.ai.llm import AllProvidersFailed, LLMChain
from app.ai.structured import attempt_timeout, generate_structured
from app.case_analysis.schemas import AnalysisDraft

VALID = json.dumps({"findings": [], "missing_information": ["SAMPLE_DATA_NOT_REAL_LAW"]})
REQUEST = httpx.Request("POST", "https://example.invalid/x")


@dataclass
class FakeProvider:
    provider: str
    model: str = "m"
    hangs: bool = False
    timeout: float = 120.0
    clock: list = field(default_factory=lambda: [0.0], repr=False)
    timeouts_seen: list = field(default_factory=list, repr=False)

    def complete_json(self, system, user, name, schema):
        self.timeouts_seen.append(self.timeout)
        if self.hangs:  # sits until its HTTP timeout fires, like an unresponsive API
            self.clock[0] += self.timeout
            raise httpx.ReadTimeout("hung", request=REQUEST)
        self.clock[0] += 2.0
        return VALID


@pytest.fixture
def now(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(structured, "_clock", lambda: clock[0])
    token = structured._request_deadline.set(None)
    yield clock
    structured._request_deadline.reset(token)


def run(chain, **kwargs):
    return asyncio.run(generate_structured(chain, AnalysisDraft, "s", "u", **kwargs))


def test_hanging_first_provider_falls_through_to_the_second(now, caplog):
    groq = FakeProvider("groq", hangs=True, clock=now)
    gemini = FakeProvider("gemini", clock=now)
    structured.start_request_budget(105.0)
    with caplog.at_level(logging.INFO, logger="pokkhoai"):
        result = run(LLMChain([groq, gemini]), budget_seconds=60.0)
    assert result.provider == "gemini" and result.attempts == 2
    assert groq.timeouts_seen == [structured.PROVIDER_TIMEOUT_SECONDS]  # not the 120 s default
    assert now[0] == pytest.approx(42.0)  # 40 s hang + 2 s answer, well inside the 60 s budget
    assert any("groq:timeout:40000ms" in str(getattr(r, "timings", "")) for r in caplog.records)
    assert any(r.getMessage() == "llm.attempt" and r.provider == "groq" and r.outcome == "timeout"
               for r in caplog.records)


def test_first_provider_leaves_budget_for_the_next_when_little_time_is_left(now):
    groq = FakeProvider("groq", hangs=True, clock=now)
    gemini = FakeProvider("gemini", clock=now)
    structured.start_request_budget(30.0)  # e.g. retrieval already used most of the request
    result = run(LLMChain([groq, gemini]), budget_seconds=60.0)
    assert result.provider == "gemini"
    assert groq.timeouts_seen == [15.0]  # 30 s left minus the 15 s reserve for the next provider


def test_every_provider_hanging_raises_with_each_reason(now):
    chain = LLMChain([FakeProvider("groq", hangs=True, clock=now), FakeProvider("gemini", hangs=True, clock=now)])
    structured.start_request_budget(105.0)
    with pytest.raises(AllProvidersFailed) as failure:
        run(chain, budget_seconds=60.0)
    assert failure.value.failures == ["groq:timeout", "gemini:timeout"]
    assert failure.value.retryable


def test_last_provider_may_use_all_remaining_time():
    assert attempt_timeout(120.0, remaining=30.0, provider_cap=40.0, reserve=0.0) == 30.0
    assert attempt_timeout(120.0, remaining=90.0, provider_cap=40.0, reserve=15.0) == 40.0
    assert attempt_timeout(20.0, remaining=90.0, provider_cap=40.0, reserve=15.0) == 20.0  # own shorter timeout wins
    assert attempt_timeout(120.0, remaining=20.0, provider_cap=40.0, reserve=15.0) == 8.0  # floor, not 5 s
