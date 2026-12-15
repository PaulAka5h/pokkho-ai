"""Per-call LLM usage metering (no content), per-feature limits, and organization token budgets.

Every provider attempt runs through `metered_call`: it times the call, takes the token counts the
provider reports (OpenAI-compatible `usage`, Gemini `usageMetadata`; estimated from the text length
when a provider reports none) and appends one `CallRecord` to the active `UsageScope`. The caller
writes the scope's records to `public.llm_usage` with `flush` (one row per attempt or cache hit).
Prompts and outputs are never stored or logged, only sizes.

Budgets: ORG_DAILY_TOKEN_BUDGET / ORG_MONTHLY_TOKEN_BUDGET (0 = unlimited), overridden per
organization in public.org_token_budgets. `check_budget` raises TokenBudgetExceeded at 100 %
(503-style problem AI_TOKEN_BUDGET_EXCEEDED, bn + en) and reports "warning" from 80 %.
"""

import json
import logging
import math
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, is_dataclass, replace
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("pokkhoai")

# Strict output caps per feature (tokens). Prompts ask for short answers; the cap stops runaway output.
MAX_OUTPUT_TOKENS: dict[str, int] = {
    "fact_extraction": 8192,
    "query_rewrite": 300,
    "query_rewrite_batch": 6000,  # a case's facts in one call; reasoning tokens count against the cap
    "case_analysis": 8000,  # headroom for a reasoning model (gpt-oss) whose reasoning counts in max_tokens
    "analysis_delta": 1500,
    "strategy": 6000,
    "client_summary_bn": 1400,
    "client_summary_en": 1000,
}
WARN_RATIO = 0.8


@dataclass
class CallRecord:
    feature: str
    provider: str
    model: str | None
    status: str = "ok"  # ok | failed | cache_hit
    reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    saved_tokens: int = 0
    estimated: bool = True
    latency_ms: int = 0


@dataclass
class UsageScope:
    feature: str
    organization_id: UUID | None = None
    case_id: UUID | None = None
    user_id: UUID | None = None
    records: list[CallRecord] = field(default_factory=list)

    @property
    def tokens(self) -> int:
        return sum(r.input_tokens + r.output_tokens for r in self.records)


_scope: ContextVar[UsageScope | None] = ContextVar("llm_usage_scope", default=None)
_call: ContextVar[CallRecord | None] = ContextVar("llm_usage_call", default=None)


@contextmanager
def usage_scope(scope: UsageScope):
    """Collect the records of every LLM call made inside (threads started with asyncio.to_thread too)."""
    token = _scope.set(scope)
    try:
        yield scope
    finally:
        _scope.reset(token)


def current_scope() -> UsageScope | None:
    return _scope.get()


def current_feature(default: str = "unknown") -> str:
    scope = _scope.get()
    return scope.feature if scope else default


def estimate_tokens(value: str) -> int:
    """Rough count when a provider reports none: ~4 Latin chars or ~2 Bangla chars per token."""
    ascii_chars = sum(1 for c in value if ord(c) < 128)
    return math.ceil(ascii_chars / 4 + (len(value) - ascii_chars) / 2)


def report_usage(input_tokens: int | None, output_tokens: int | None, cached_tokens: int | None = None) -> None:
    """Called by a provider with the counts its API returned for the current call."""
    record = _call.get()
    if record is None or input_tokens is None:
        return
    record.input_tokens = int(input_tokens)
    record.output_tokens = int(output_tokens or 0)
    record.cached_tokens = int(cached_tokens or 0)
    record.estimated = False


def with_output_cap(llm: Any, feature: str) -> Any:
    """The provider (or chain) with its max output tokens set for this feature."""
    cap = MAX_OUTPUT_TOKENS.get(feature)
    providers = getattr(llm, "providers", None)
    if providers is not None and is_dataclass(llm):
        return replace(llm, providers=[with_output_cap(p, feature) for p in providers])
    if cap and is_dataclass(llm) and hasattr(llm, "max_tokens"):
        return replace(llm, max_tokens=cap)
    return llm


def metered_call(llm: Any, system: str, user: str, schema_name: str, schema: dict) -> str:
    """One provider attempt, recorded in the active scope (also when it fails)."""
    record = CallRecord(current_feature(schema_name), getattr(llm, "provider", "unknown"),
                        getattr(llm, "model", None))
    token = _call.set(record)
    started = time.monotonic()
    try:
        raw = llm.complete_json(system, user, schema_name, schema)
    except Exception as error:
        from app.ai.llm import failure_reason

        record.status, record.reason = "failed", failure_reason(error)
        raise
    else:
        if record.estimated:
            record.input_tokens = estimate_tokens(system) + estimate_tokens(user)
            record.output_tokens = estimate_tokens(raw)
        return raw
    finally:
        _call.reset(token)
        record.latency_ms = int((time.monotonic() - started) * 1000)
        _append(record)


def record_cache_hit(feature: str, provider: str, model: str | None, saved_tokens: int) -> None:
    _append(CallRecord(feature, provider, model, status="cache_hit", saved_tokens=max(0, saved_tokens),
                       estimated=False))


def _append(record: CallRecord) -> None:
    scope = _scope.get()
    if scope is not None:
        scope.records.append(record)
    logger.info("llm.usage", extra={"event": "llm.usage", "feature": record.feature, "provider": record.provider,
                                     "model": record.model, "status": record.status, "reason": record.reason,
                                     "input_tokens": record.input_tokens, "output_tokens": record.output_tokens,
                                     "cached_tokens": record.cached_tokens, "latency_ms": record.latency_ms,
                                     "estimated": record.estimated})


_INSERT = text(
    """
    INSERT INTO public.llm_usage (organization_id, case_id, user_id, feature, provider, model, status, reason,
      input_tokens, output_tokens, cached_tokens, saved_tokens, estimated, latency_ms)
    VALUES (:o, :c, :u, :f, :p, :m, :st, :r, :i, :out, :ca, :sv, :e, :l)
    """
)


async def flush(session: AsyncSession, scope: UsageScope) -> None:
    """Write the scope's records (never raises: metering must not break the feature)."""
    if not scope.records or scope.organization_id is None:
        return
    rows = [{"o": scope.organization_id, "c": scope.case_id, "u": scope.user_id, "f": r.feature[:64],
             "p": r.provider[:64], "m": (r.model or None) and r.model[:200], "st": r.status,
             "r": (r.reason or None) and r.reason[:120], "i": r.input_tokens, "out": r.output_tokens,
             "ca": r.cached_tokens, "sv": r.saved_tokens, "e": r.estimated, "l": r.latency_ms}
            for r in scope.records]
    try:
        async with session.begin_nested():
            await session.execute(_INSERT, rows)
        scope.records.clear()
    except Exception as error:
        logger.warning("llm.usage_write_failed", extra={"event": "llm.usage_write_failed",
                                                         "exception_type": type(error).__name__})


# ---------------------------------------------------------------------- budgets
TOKEN_BUDGET_EXCEEDED = "AI_TOKEN_BUDGET_EXCEEDED"
TOKEN_BUDGET_DETAIL = ("Your organization has used its AI token budget for this period. Try again after it resets "
                       "or ask your administrator to raise it. / আপনার প্রতিষ্ঠানের এই সময়ের AI টোকেন সীমা শেষ হয়ে "
                       "গেছে। সীমা নতুন করে শুরু হলে আবার চেষ্টা করুন, অথবা প্রশাসককে সীমা বাড়াতে বলুন।")


class TokenBudgetExceeded(RuntimeError):
    def __init__(self, period: str, used: int, limit: int):
        super().__init__(f"token budget exceeded ({period})")
        self.period, self.used, self.limit = period, used, limit
        self.retryable = True  # a long job pauses and resumes when the period resets


@dataclass(frozen=True)
class BudgetStatus:
    daily_used: int
    daily_limit: int  # 0 = unlimited
    monthly_used: int
    monthly_limit: int
    state: str  # ok | warning | exceeded

    def as_dict(self) -> dict:
        return {"daily_used": self.daily_used, "daily_limit": self.daily_limit, "monthly_used": self.monthly_used,
                "monthly_limit": self.monthly_limit, "state": self.state}


def _state(used: int, limit: int) -> str:
    if not limit:
        return "ok"
    if used >= limit:
        return "exceeded"
    return "warning" if used >= WARN_RATIO * limit else "ok"


async def budget_status(session: AsyncSession, organization_id: UUID, settings) -> BudgetStatus:
    row = (await session.execute(text(
        """
        SELECT
          coalesce(sum(input_tokens + output_tokens) FILTER (
            WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'Asia/Dhaka') AT TIME ZONE 'Asia/Dhaka'), 0),
          coalesce(sum(input_tokens + output_tokens), 0),
          (SELECT daily_tokens FROM public.org_token_budgets WHERE organization_id = :o),
          (SELECT monthly_tokens FROM public.org_token_budgets WHERE organization_id = :o)
        FROM public.llm_usage
        WHERE organization_id = :o
          AND created_at >= date_trunc('month', now() AT TIME ZONE 'Asia/Dhaka') AT TIME ZONE 'Asia/Dhaka'
        """), {"o": organization_id})).one()
    daily_limit = row[2] if row[2] is not None else settings.org_daily_token_budget
    monthly_limit = row[3] if row[3] is not None else settings.org_monthly_token_budget
    daily, monthly = int(row[0]), int(row[1])
    states = (_state(daily, daily_limit), _state(monthly, monthly_limit))
    state = "exceeded" if "exceeded" in states else "warning" if "warning" in states else "ok"
    return BudgetStatus(daily, int(daily_limit), monthly, int(monthly_limit), state)


async def check_budget(session: AsyncSession, organization_id: UUID, settings) -> BudgetStatus:
    """Raise TokenBudgetExceeded at 100 %; log a warning from 80 %."""
    status = await budget_status(session, organization_id, settings)
    if status.state == "exceeded":
        period = "daily" if status.daily_limit and status.daily_used >= status.daily_limit else "monthly"
        logger.warning("ai.token_budget_exceeded", extra={"event": "ai.token_budget_exceeded", "period": period,
                                                           "organization_id": str(organization_id)})
        used, limit = ((status.daily_used, status.daily_limit) if period == "daily"
                       else (status.monthly_used, status.monthly_limit))
        raise TokenBudgetExceeded(period, used, limit)
    if status.state == "warning":
        logger.warning("ai.token_budget_warning", extra={"event": "ai.token_budget_warning",
                                                          "organization_id": str(organization_id)})
    return status


def compact_json(value: Any) -> str:
    """Smallest stable JSON for prompts and cache keys (no spaces, Unicode kept)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, default=str)
