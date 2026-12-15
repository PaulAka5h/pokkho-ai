"""One entry point for structured LLM calls: budget check, result cache, metered providers, usage rows.

    budget (org daily/monthly)  ->  cache (feature + normalized input + model chain + prompt version)
      -> provider chain (app.ai.structured: one repair, next provider at once on 429/503)
      -> llm_usage rows (also for failed attempts and cache hits) -> cache store

A cache hit returns the stored, re-validated answer without calling a model. The cache is per
organization (row level security), insert-only, and holds validated model output only, never prompts.
"""

import hashlib
import logging
from dataclasses import dataclass
from collections.abc import Callable
from typing import Any, TypeVar
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.structured import DEFAULT_CALL_BUDGET_SECONDS, Generated, generate_structured
from app.ai.usage import (
    UsageScope,
    check_budget,
    compact_json,
    flush,
    record_cache_hit,
    usage_scope,
    with_output_cap,
)
from app.database import user_transaction

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("pokkhoai")


@dataclass(frozen=True)
class AIContext:
    """Who is asking, for which organization and case (usage rows, budget, cache scope)."""

    session_factory: async_sessionmaker[AsyncSession]
    user_id: UUID
    organization_id: UUID
    case_id: UUID | None
    settings: Any


def chain_signature(llm: Any) -> str:
    signature = getattr(llm, "signature", None)
    if isinstance(signature, str):
        return signature
    return f"{getattr(llm, 'provider', 'unknown')}/{getattr(llm, 'model', '')}"


def cache_key(feature: str, prompt_version: str, llm: Any, cache_input: Any, case_id: UUID | None = None) -> str:
    """Per case: a cached answer is only ever reused (and readable, RLS) within the case it was made for."""
    material = "\n".join([feature, prompt_version, chain_signature(llm), str(case_id or ""), compact_json(cache_input)])
    return hashlib.sha256(material.encode()).hexdigest()


async def cache_get(session: AsyncSession, organization_id: UUID, key: str) -> dict | None:
    row = (await session.execute(text(
        "SELECT result, provider, model, input_tokens, output_tokens FROM public.llm_result_cache "
        "WHERE organization_id = :o AND cache_key = :k"), {"o": organization_id, "k": key})).mappings().first()
    return dict(row) if row else None


async def cache_put(session: AsyncSession, organization_id: UUID, feature: str, key: str, prompt_version: str,
                    generated: Generated, tokens: tuple[int, int], case_id: UUID | None = None) -> None:
    try:
        async with session.begin_nested():
            await session.execute(text(
                """
                INSERT INTO public.llm_result_cache (organization_id, case_id, feature, cache_key, prompt_version,
                  provider, model, result, input_tokens, output_tokens)
                VALUES (:o, :c, :f, :k, :pv, :p, :m, CAST(:r AS jsonb), :i, :out)
                ON CONFLICT (organization_id, cache_key) DO NOTHING
                """), {"o": organization_id, "c": case_id, "f": feature, "k": key, "pv": prompt_version,
                       "p": generated.provider, "m": generated.model,
                       "r": generated.value.model_dump_json(), "i": tokens[0], "out": tokens[1]})
    except Exception as error:  # the cache must never break the feature
        logger.warning("llm.cache_write_failed", extra={"event": "llm.cache_write_failed",
                                                         "exception_type": type(error).__name__})


async def structured_call(
    ctx: AIContext,
    llm: Any,
    model_cls: type[T],
    system: str,
    user: str,
    *,
    feature: str,
    prompt_version: str,
    cache_input: Any = None,
    budget_seconds: float = DEFAULT_CALL_BUDGET_SECONDS,
    accept: Callable[[T], bool] | None = None,
) -> Generated[T]:
    """Budget, cache, providers, usage. `cache_input=None` disables the cache for this call.

    `accept` (see generate_structured) rejects an implausible answer at one provider so the next is tried;
    an answer nobody confirmed is returned but never cached."""
    scope = UsageScope(feature, ctx.organization_id, ctx.case_id, ctx.user_id)
    key = cache_key(feature, prompt_version, llm, cache_input, ctx.case_id) if cache_input is not None else None
    async with user_transaction(ctx.session_factory, ctx.user_id) as session:
        await check_budget(session, ctx.organization_id, ctx.settings)
        hit = await cache_get(session, ctx.organization_id, key) if key else None
        if hit is not None:
            try:
                value = model_cls.model_validate(hit["result"])
            except ValidationError:
                hit = None  # schema changed since it was stored: call the model
            else:
                with usage_scope(scope):
                    record_cache_hit(feature, hit["provider"], hit["model"],
                                     int(hit["input_tokens"]) + int(hit["output_tokens"]))
                await flush(session, scope)
                return Generated(value, "ai", hit["provider"], hit["model"], 0, ["cache_hit"], cache_hit=True)
    try:
        with usage_scope(scope):
            generated = await generate_structured(with_output_cap(llm, feature), model_cls, system, user,
                                                  budget_seconds=budget_seconds, accept=accept)
    finally:
        records = list(scope.records)
        async with user_transaction(ctx.session_factory, ctx.user_id) as session:
            await flush(session, scope)
    if key and generated.accepted:
        ok = [r for r in records if r.status == "ok"]
        tokens = (sum(r.input_tokens for r in records), sum(r.output_tokens for r in ok))
        async with user_transaction(ctx.session_factory, ctx.user_id) as session:
            await cache_put(session, ctx.organization_id, feature, key, prompt_version, generated, tokens, ctx.case_id)
    return generated
