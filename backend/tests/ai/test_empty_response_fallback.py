"""An empty or truncated completion is a provider failure (next provider), not a valid "no findings".

httpx.MockTransport stands in for Groq/OpenRouter; nothing reaches the network.
"""

import asyncio
import json
import logging

import httpx
import pytest

from app.ai.llm import AllProvidersFailed, BadCompletion, LLMChain, OpenAICompatibleLLM, failure_reason, resolve_chain
from app.ai.structured import generate_structured
from app.case_analysis.schemas import AnalysisDraft
from app.config import Settings

SAMPLE = "SAMPLE_DATA_NOT_REAL_LAW"
EMPTY = {"findings": [], "missing_information": []}
FINDING = {
    "offence_or_claim": f"{SAMPLE} offence", "chunk_id": "00000000-0000-0000-0000-000000000001",
    "quote": SAMPLE, "quote_ref": {"chunk_id": "00000000-0000-0000-0000-000000000001", "sentences": [1]},
    "elements": [{"element": "x", "element_quote": SAMPLE, "element_quote_sentences": [1],
                  "matched_fact_id": None, "status": "missing"}],
    "strength": "weak", "reasons": ["r"]}
ANSWER = {"findings": [FINDING], "missing_information": []}


def completion(content, finish="stop", reasoning=0):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 4000,
                      "completion_tokens_details": {"reasoning_tokens": reasoning}}}


def provider(name, payload, bodies=None, **kwargs):
    def handler(request):
        if bodies is not None:
            bodies.append(json.loads(request.content))
        return httpx.Response(200, json=payload)
    return OpenAICompatibleLLM("https://example.invalid/v1", f"{name}-model", 30.0, httpx.MockTransport(handler),
                               provider=name, api_key="k", json_mode="json_object", **kwargs)


def run(chain):
    return asyncio.run(generate_structured(chain, AnalysisDraft, "s", "u", accept=lambda d: bool(d.findings)))


def test_truncated_and_empty_completions_are_failures_with_their_own_reason():
    cut = provider("groq", completion("", finish="length", reasoning=4000))
    with pytest.raises(BadCompletion) as error:
        cut.complete_json("s", "u", "AnalysisDraft", {})
    assert failure_reason(error.value) == "truncated"
    blank = provider("groq", completion("  "))
    with pytest.raises(BadCompletion) as error:
        blank.complete_json("s", "u", "AnalysisDraft", {})
    assert failure_reason(error.value) == "empty_response"


@pytest.mark.parametrize("first", [completion("", finish="length", reasoning=4000), completion(""),
                                   completion(json.dumps(EMPTY))])
def test_first_provider_empty_truncated_or_no_findings_falls_back_to_the_second(first):
    chain = LLMChain([provider("groq", first), provider("openrouter", completion(json.dumps(ANSWER)))])
    result = run(chain)
    assert result.provider == "openrouter" and result.accepted and len(result.value.findings) == 1
    assert result.attempts == 2


def test_no_findings_from_every_provider_is_returned_not_failed_and_not_cacheable():
    empty = completion(json.dumps(EMPTY))
    result = run(LLMChain([provider("groq", empty), provider("openrouter", empty)]))
    assert result.value.findings == [] and result.accepted is False and result.provider == "groq"
    assert "result_not_confirmed_by_other_provider" in result.warnings


def test_all_providers_truncated_raises_with_reasons():
    cut = completion("", finish="length")
    with pytest.raises(AllProvidersFailed) as failure:
        run(LLMChain([provider("groq", cut), provider("openrouter", cut)]))
    assert failure.value.failures == ["groq:truncated", "openrouter:truncated"]


def test_request_carries_reasoning_effort_and_max_tokens_and_the_response_is_logged(caplog):
    bodies: list = []
    llm = provider("groq", completion(json.dumps(ANSWER), reasoning=300), bodies,
                   reasoning_effort="low", max_tokens=8000)
    with caplog.at_level(logging.INFO, logger="pokkhoai"):
        llm.complete_json("s", "u", "AnalysisDraft", {})
    assert bodies[0]["reasoning_effort"] == "low" and bodies[0]["max_tokens"] == 8000
    (log,) = [r for r in caplog.records if r.getMessage() == "llm.response"]
    assert (log.finish_reason, log.max_tokens, log.reasoning_tokens, log.input_tokens) == ("stop", 8000, 300, 1200)
    assert log.response_chars == len(json.dumps(ANSWER))


def test_groq_gpt_oss_gets_low_reasoning_effort_other_models_do_not():
    def chain(model):
        settings = Settings(llm_approved_providers="groq", llm_fallback_chain="groq", groq_api_key="k",
                            groq_model=model, llm_provider=None)
        return resolve_chain(settings).providers[0]
    assert chain("openai/gpt-oss-120b").reasoning_effort == "low"
    assert chain("llama-3.3-70b-versatile").reasoning_effort is None
