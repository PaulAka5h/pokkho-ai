"""Structured generation: provider chain, one repair, then AllProvidersFailed (never a fake answer).

Used by case analysis, strategy, and hearing reassessment. Candidates are the
providers of the chain in order (app.ai.llm.resolve_chain: e.g. gemini,
gemini_fallback, groq, openrouter), or one provider and its
GEMINI_FALLBACK_MODEL. For each candidate:
- 429 / 503, a timeout, or any other HTTP/transport error: move on to the next
  provider at once (no backoff; free tiers recover slower than a request waits);
- invalid JSON or a schema mismatch: ask the same provider once more with the
  validation errors (field paths and messages, never input values), then move on.
If no provider answers, AllProvidersFailed is raised with every provider's reason; callers save
nothing and the API answers 503 AI_PROVIDERS_UNAVAILABLE (bn + en).

Per-provider timeout: one provider never gets the whole budget. Each attempt's HTTP timeout is
min(the provider's own timeout, PROVIDER_TIMEOUT_SECONDS, time left minus NEXT_PROVIDER_RESERVE_SECONDS
while another provider is still waiting), but never below MIN_ATTEMPT_SECONDS. A provider that times out
moves on to the next one in LLM_FALLBACK_CHAIN.

Time budget: each call has its own budget (budget_seconds; strategy and analysis
pass their own) capped by the HTTP request's deadline (REQUEST_BUDGET_SECONDS,
started by the request middleware), so the API answers before the frontend's
120 s BACKEND_TIMEOUT_MS. Each attempt's HTTP timeout is cut to the time left, and
an attempt that cannot fit is skipped.

Logged (never prompts or outputs): llm.started (budget and request time left), llm.attempt (provider,
model, attempt, outcome, elapsed_ms, timeout_s, remaining_s), llm.provider_failed (provider, model,
reason, elapsed_ms), llm.answered (provider, model, attempts, schema, elapsed_ms),
llm.all_providers_failed (reasons, per-provider timings, elapsed_ms).
"""

import asyncio
import logging
import time
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field, is_dataclass, replace
from typing import Generic, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.ai.llm import AllProvidersFailed, BadCompletion, LLMChain, StructuredLLM, failure_reason, strict_json_schema
from app.ai.usage import metered_call

T = TypeVar("T", bound=BaseModel)

# Frontend BACKEND_TIMEOUT_MS is 120 s; keep the rest for retrieval, the database and the proxy.
REQUEST_BUDGET_SECONDS = 105.0
DEFAULT_CALL_BUDGET_SECONDS = 100.0
MIN_ATTEMPT_SECONDS = 8.0  # do not start an attempt with less time than this left
PROVIDER_TIMEOUT_SECONDS = 40.0  # one attempt's HTTP timeout; a slow provider must not eat the budget
NEXT_PROVIDER_RESERVE_SECONDS = 15.0  # kept for the next provider in the chain, if there is one
MAX_REPAIR_ERRORS = 15

logger = logging.getLogger("pokkhoai")
_request_deadline: ContextVar[float | None] = ContextVar("llm_request_deadline", default=None)
_clock: Callable[[], float] = time.monotonic


def start_request_budget(seconds: float = REQUEST_BUDGET_SECONDS) -> None:
    """Called once per HTTP request (middleware): no LLM call in it may run past this deadline."""
    _request_deadline.set(_clock() + seconds)


@dataclass
class Generated(Generic[T]):
    value: T
    origin: str  # always "ai": a model answered
    provider: str
    model: str | None
    attempts: int
    warnings: list[str] = field(default_factory=list)
    accepted: bool = True  # False: valid but rejected by `accept` at every provider; this is the first of them
    cache_hit: bool = False  # answered from llm_result_cache (app.ai.gateway); no model was called


def candidates(llm: StructuredLLM | LLMChain) -> list[StructuredLLM]:
    if isinstance(llm, LLMChain):
        return list(llm.providers)
    fallback = getattr(llm, "fallback_model", None)
    if fallback and fallback != llm.model and is_dataclass(llm):
        return [llm, replace(llm, model=fallback, fallback_model=None)]
    return [llm]


def attempt_timeout(own: float | None, remaining: float, provider_cap: float, reserve: float) -> float:
    """HTTP timeout for one attempt: the provider cap, leaving `reserve` seconds for the next provider
    (never less than MIN_ATTEMPT_SECONDS, never more than the time left)."""
    timeout = min(own, provider_cap) if own is not None else provider_cap
    return min(timeout, max(remaining - reserve, MIN_ATTEMPT_SECONDS), remaining)


def _bounded(llm: StructuredLLM, timeout: float) -> StructuredLLM:
    """The same provider with its HTTP timeout set for this attempt."""
    if is_dataclass(llm) and getattr(llm, "timeout", None) is not None:
        return replace(llm, timeout=timeout)
    return llm


def _error_reason(error: Exception) -> str:
    if isinstance(error, (httpx.HTTPError, BadCompletion)):
        return failure_reason(error)
    if isinstance(error, ValidationError) and any(e["type"] != "json_invalid" for e in error.errors()):
        return "schema_validation"
    return "invalid_json"


def validation_summary(error: Exception) -> str:
    """What was wrong, by field path; no input values (they may hold case text)."""
    if isinstance(error, ValidationError):
        lines = [f"- {'.'.join(str(p) for p in e['loc']) or '(root)'}: {e['msg']}"
                 for e in error.errors(include_input=False, include_url=False)[:MAX_REPAIR_ERRORS]]
        more = error.error_count() - len(lines)
        return "\n".join(lines + ([f"- ... and {more} more"] if more > 0 else []))
    return "- The answer was not valid JSON."


MAX_REPAIR_CHARS = 24000


def repair_prompt(raw: str, error: Exception) -> str:
    """Only the invalid answer and what was wrong; the original input is not sent again (tokens)."""
    return ("<previous_answer>\n" + raw[:MAX_REPAIR_CHARS] + "\n</previous_answer>\n"
            "<validation_errors>\n" + validation_summary(error) + "\n</validation_errors>\n"
            "Your previous answer did not match the required JSON schema. Return the complete corrected "
            "JSON object only, fixing every listed error and keeping everything else the same.")


@dataclass
class _Run:
    attempts: int = 0
    warnings: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    timings: list[str] = field(default_factory=list)  # "provider:outcome:ms", for the final log
    started: float = 0.0


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


def _failed(state: _Run, llm: StructuredLLM, reason: str, elapsed: float = 0.0) -> None:
    state.reasons.append(f"{llm.provider}:{reason}")
    state.warnings.append(f"provider_error:{reason}@{llm.provider}/{llm.model}")
    logger.warning("llm.provider_failed", extra={"event": "llm.provider_failed", "provider": llm.provider,
                                                  "model": llm.model, "reason": reason,
                                                  "elapsed_ms": _ms(elapsed)})


def _attempt_log(state: _Run, llm: StructuredLLM, attempt: int, outcome: str, began: float,
                 timeout: float, remaining: float) -> float:
    elapsed = _clock() - began
    state.timings.append(f"{llm.provider}:{outcome}:{_ms(elapsed)}ms")
    logger.info("llm.attempt", extra={
        "event": "llm.attempt", "provider": llm.provider, "model": llm.model, "attempt": attempt + 1,
        "outcome": outcome, "elapsed_ms": _ms(elapsed), "timeout_s": round(timeout, 1),
        "remaining_s": round(remaining, 1)})
    return elapsed


async def _try(llm: StructuredLLM, model_cls: type[T], system: str, user: str, schema: dict,
               deadline: float, state: _Run, provider_cap: float, reserve: float) -> T | None:
    prompt = user
    for attempt in range(2):  # the answer, then at most one repair
        remaining = deadline - _clock()
        if remaining < MIN_ATTEMPT_SECONDS:
            state.timings.append(f"{llm.provider}:deadline:0ms")
            logger.warning("llm.attempt_skipped", extra={
                "event": "llm.attempt_skipped", "provider": llm.provider, "remaining_s": round(remaining, 1),
                "spent_s": round(_clock() - state.started, 1)})
            _failed(state, llm, "deadline")
            return None
        timeout = attempt_timeout(getattr(llm, "timeout", None), remaining, provider_cap, reserve)
        state.attempts += 1
        raw = ""
        began = _clock()
        try:
            raw = await asyncio.to_thread(metered_call, _bounded(llm, timeout), system, prompt,
                                          model_cls.__name__, schema)
            value = model_cls.model_validate_json(raw)
            _attempt_log(state, llm, attempt, "ok", began, timeout, remaining)
            return value
        except httpx.HTTPError as error:
            reason = _error_reason(error)
            elapsed = _attempt_log(state, llm, attempt, reason, began, timeout, remaining)
            _failed(state, llm, reason, elapsed)
            return None  # 429/503/timeouts: the next provider, at once
        except (ValidationError, ValueError) as error:
            reason = _error_reason(error)
            elapsed = _attempt_log(state, llm, attempt, reason, began, timeout, remaining)
            if attempt == 1 or not raw:
                _failed(state, llm, reason + ("_after_repair" if attempt else ""), elapsed)
                return None
            state.warnings.append(f"repair_requested:{reason}@{llm.provider}/{llm.model}")
            prompt = repair_prompt(raw, error)
    return None


async def generate_structured(
    llm: StructuredLLM | LLMChain,
    model_cls: type[T],
    system: str,
    user: str,
    budget_seconds: float = DEFAULT_CALL_BUDGET_SECONDS,
    provider_timeout: float = PROVIDER_TIMEOUT_SECONDS,
    accept: Callable[[T], bool] | None = None,
) -> Generated[T]:
    """The first provider whose answer validates; AllProvidersFailed when none does.

    `provider_timeout` caps one attempt, so a provider that hangs cannot use the whole budget.
    `accept` rejects a valid but implausible answer (e.g. no findings although provisions were retrieved):
    the next provider is tried, and if none is accepted the first valid answer is returned (accepted=False).
    """
    state = _Run(started=_clock())
    if isinstance(llm, LLMChain):
        state.warnings.extend(f"provider_skipped:{s}" for s in llm.skipped)
    schema = strict_json_schema(model_cls.model_json_schema())
    own = _clock() + budget_seconds
    request = _request_deadline.get()
    deadline = min(own, request) if request is not None else own
    pool = candidates(llm)
    logger.info("llm.started", extra={
        "event": "llm.started", "schema": model_cls.__name__, "providers": ",".join(c.provider for c in pool),
        "budget_s": round(budget_seconds, 1), "time_left_s": round(deadline - state.started, 1),
        "request_time_left_s": round(request - state.started, 1) if request is not None else None})
    held: tuple[StructuredLLM, T] | None = None  # first valid answer that `accept` refused
    for index, candidate in enumerate(pool):
        reserve = NEXT_PROVIDER_RESERVE_SECONDS if index < len(pool) - 1 else 0.0
        value = await _try(candidate, model_cls, system, user, schema, deadline, state, provider_timeout, reserve)
        if value is not None and accept is not None and not accept(value):
            held = held or (candidate, value)
            state.reasons.append(f"{candidate.provider}:rejected_result")
            state.warnings.append(f"result_rejected@{candidate.provider}/{candidate.model}")
            logger.warning("llm.result_rejected", extra={"event": "llm.result_rejected", "provider": candidate.provider,
                                                          "model": candidate.model, "schema": model_cls.__name__})
            value = None
        elif value is not None:
            logger.info("llm.answered", extra={"event": "llm.answered", "provider": candidate.provider,
                                                "model": candidate.model, "attempts": state.attempts,
                                                "schema": model_cls.__name__,
                                                "elapsed_ms": _ms(_clock() - state.started),
                                                "timings": ",".join(state.timings)})
            return Generated(value, "ai", candidate.provider, candidate.model, state.attempts, state.warnings)
        if deadline - _clock() < MIN_ATTEMPT_SECONDS:
            state.warnings.append("llm_time_budget_exhausted")
            break
    if held is not None:  # every provider that answered gave the same implausible answer: it may be the truth
        candidate, value = held
        state.warnings.append("result_not_confirmed_by_other_provider")
        return Generated(value, "ai", candidate.provider, candidate.model, state.attempts, state.warnings,
                         accepted=False)
    logger.error("llm.all_providers_failed", extra={
        "event": "llm.all_providers_failed", "schema": model_cls.__name__, "attempts": state.attempts,
        "reasons": ",".join(state.reasons) or "no_attempt", "timings": ",".join(state.timings),
        "elapsed_ms": _ms(_clock() - state.started)})
    raise AllProvidersFailed(state.reasons)
