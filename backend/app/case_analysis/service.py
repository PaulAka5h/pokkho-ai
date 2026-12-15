"""Case analysis pipeline (Step D).

confirmed facts (case_facts_for_analysis) -> per-fact queries -> hybrid
retrieval with the incident-date filter -> abstain check -> element-by-element
findings (model; AllProvidersFailed saves nothing) -> deterministic verification -> new immutable
version, with the exact inputs recorded (app.case_analysis.provenance).
"""

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.gateway import AIContext, structured_call
from app.ai.llm import LLMChain
from app.ai.usage import UsageScope, check_budget, flush, usage_scope
from app.config import Settings

# Analysis's own LLM deadline; a hearing update then leaves strategy time of its own.
ANALYSIS_BUDGET_SECONDS = 60.0
from app.auth.repository import write_audit_event
from app.case_analysis.analyzer import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    FactInput,
    ProvisionInput,
    build_user_prompt,
    clean_missing,
    prompt_stats,
    select_provisions,
)
from app.case_analysis.delta import DELTA_PROMPT_VERSION, DELTA_SYSTEM, AnalysisDelta, apply_delta, delta_prompt, eligible
from app.case_analysis.provenance import (
    CurrentState,
    FactSelection,
    current_state,
    document_ids_of,
    document_names,
    facts_hash,
    hearing_labels,
    latest_hearing_basis,
    outdated_reasons,
    select_facts,
)
from app.case_analysis.schemas import AnalysisDraft
from app.database import user_transaction
from app.facts import repository as facts_repo
from app.precedents.search import (
    UNAVAILABLE_WARNING, areas_of, cited_statutes, search_precedents, verify_precedents,
)
from app.rag.search.providers import QueryEmbedder, Reranker
from app.rag.search.query_rewrite import QueryRewriter, get_query_rewriter, resolve_rewrites
from app.rag.search.retrieval import DEFAULT_FUSION, KEYWORD_ONLY_WARNING, hybrid_search, rewritten_search
from app.rag.quote_locator import segment_hint
from app.rag.text import BANGLA_STOPWORDS, normalize_for_match
from app.rag.verifier import (
    NO_PRECEDENT_NOTE,
    diagnose_quote,
    judgments_available,
    load_chunks,
    locate_in_chunk,
    scrub,
    verify_citation,
)

logger = logging.getLogger("pokkhoai")
QUERIES_PER_FACT = 2
HITS_PER_QUERY = 5
CASE_HITS = 10  # hits taken from the whole-case query


NO_PROVISION_MISSING = (
    "No approved statute provision matched the confirmed facts; add facts naming the act complained of, "
    "the parties and the dates. / নিশ্চিত তথ্যের সাথে অনুমোদিত আইনের কোনো ধারা মেলেনি; অভিযুক্ত কাজ, পক্ষ ও তারিখ "
    "সংক্রান্ত তথ্য যোগ করুন।")


class AnalysisError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


@dataclass
class Thresholds:
    min_similarity: float  # cosine-only reranker: cosine similarity of the best hit
    min_rerank_score: float  # cross-encoder score when a real reranker runs


# Keyword-only fallback gate (heuristic, not calibrated): a full-text hit counts only if
# it shares this many distinct content words with the fact. Generic overlap ("law",
# "section", the SAMPLE label) must not turn an unrelated fact into a legal finding.
KEYWORD_MIN_SHARED_WORDS = 3
_TOKEN = re.compile(r"[^\s.,;:!?()\[\]{}\"'“”‘’।/-]+")
_EN_STOP = frozenset(
    "the and that this with from have been were which their there would shall under into upon such "
    "other about after before being when where what also only than then them they will your said "
    "sample_data_not_real_law sample data real section act law".split()
)


def _content_words(text_value: str) -> set[str]:
    words = {w.lower() for w in _TOKEN.findall(normalize_for_match(text_value))}
    return {w for w in words if len(w) >= 4 and w not in _EN_STOP and w not in BANGLA_STOPWORDS}


def keyword_support(statement: str, chunk_text: str) -> int:
    """Distinct content words of the fact that also occur in the provision text."""
    return len(_content_words(statement) & _content_words(chunk_text))


def fact_queries(fact: FactInput) -> list[str]:
    """Multi-query per fact: the statement, plus its content words (names and filler removed)."""
    statement = normalize_for_match(fact.statement)
    words = [w for w in statement.split() if len(w) > 3 and not w[:1].isupper()]
    queries = [statement]
    if len(words) >= 3:
        queries.append(" ".join(words))
    return queries[:QUERIES_PER_FACT]


CASE_QUERY_CHARS = 1000  # the same limit as the research search box (ResearchSearchRequest.query)
CASE_QUERY_WEIGHT = DEFAULT_FUSION.original  # the whole-case query counts like a typed query in rewritten_search


def case_query(facts: list[FactInput]) -> str:
    """One query for the whole case: every fact's statement, each cut to its share of CASE_QUERY_CHARS.

    Single facts pull in whatever section matches their wording (a police statement finds CrPC s.162); the
    case as a whole is about a cheque, a gas explosion, ... and finds the offence provision, like a lawyer's
    own query in /research/search."""
    share = max(80, CASE_QUERY_CHARS // max(1, len(facts)))
    parts = [" ".join(normalize_for_match(f.statement).split())[:share] for f in facts]
    return " ".join(parts)[:CASE_QUERY_CHARS]


_BANGLA_CHAR = re.compile(r"[ঀ-৿]")
CROSS_LANGUAGE_MARGIN = 0.03  # e5 scores an English query against Bangla statute text ~0.03-0.05 below English text


def query_language(text_value: str) -> str:
    """"bn" when most letters are Bangla script, else "en" (the language the statute text must be searched in too)."""
    letters = [c for c in text_value if c.isalpha()]
    return "bn" if letters and sum(bool(_BANGLA_CHAR.match(c)) for c in letters) * 2 > len(letters) else "en"


def other_language(language: str) -> str:
    return "en" if language == "bn" else "bn"


def _variant_in(rewrite, target: str, fallback: str) -> str:
    """The rewrite's variant written in `target` (the LLM's Bangla/English rendering), else the query as typed."""
    if rewrite is not None and not rewrite.failed:
        for candidate in rewrite.queries[1:]:
            if query_language(candidate) == target and not (target == "en" and candidate == fallback):
                return candidate
    return fallback


SAME_LANGUAGE_WINDOW = 0.04  # cosine only: a hit must be within this of the best relevant hit (e5-small scores crowd 0.80-0.88)
OTHER_LANGUAGE_WINDOW = 0.02  # a statute in the other language must be this close to the best same-language score
OTHER_LANGUAGE_HITS = 2  # and at most this many of them are kept


def passes_gate(entry: dict, threshold: float, facts_language: str, using_reranker: bool) -> bool:
    """The absolute relevance gate. A statute in the other language than the facts is gated a little lower
    (CROSS_LANGUAGE_MARGIN); only for cosine scores, a cross-encoder score is language-neutral."""
    other = not using_reranker and entry["hit"].language not in (None, facts_language)
    return entry["score"] >= threshold - (CROSS_LANGUAGE_MARGIN if other else 0.0)


def relevant_entries(ranked: list[dict], threshold: float, facts_language: str, using_reranker: bool) -> list[dict]:
    """The provisions that may reach the prompt, in rank order.

    - A chunk with no section number is never sent (a preamble or table cannot be cited as a provision).
    - Cosine scores (no real reranker) are compressed, so after the absolute gate a hit must also be within
      SAME_LANGUAGE_WINDOW of the best one: a case about a cheque no longer receives every Finance Act at 0.83.
    - Statutes in the other language than the facts: at most OTHER_LANGUAGE_HITS, and only within
      OTHER_LANGUAGE_WINDOW of the best same-language score (when there is none, the margin gate decides).
    """
    numbered = [e for e in ranked if str(e["hit"].section_number or "").strip().lower() not in ("", "none")]
    passing = [e for e in numbered if passes_gate(e, threshold, facts_language, using_reranker)]
    if using_reranker:
        return passing
    is_other = lambda e: e["hit"].language not in (None, facts_language)  # noqa: E731
    same = [e for e in passing if not is_other(e)]
    best_same = max((e["score"] for e in same), default=None)
    if best_same is not None:
        same = [e for e in same if e["score"] >= best_same - SAME_LANGUAGE_WINDOW]
    other = [e for e in passing if is_other(e)]
    if best_same is not None:
        other = [e for e in other if e["score"] >= best_same - OTHER_LANGUAGE_WINDOW]
    keep = {id(e) for e in [*same, *other[:OTHER_LANGUAGE_HITS]]}
    return [e for e in passing if id(e) in keep]


async def _retrieve(session, facts, embedder, reranker, incident_date, language,
                    keyword_fallback: bool = True, rewriter: QueryRewriter | None = None,
                    llm_calls: list[int] | None = None, case_id: UUID | None = None) -> tuple[list[dict], list[str]]:
    """The same retrieval as /research/search (rewritten_search: hybrid search of the query and its LLM
    variants), run for the whole case and for each fact; the lists are fused by weighted RRF.

    A provision is ranked by how many of these searches found it and how high, so the section the whole
    case is about outranks one a single fact happens to resemble. Its `score` (relevance gate) stays the
    best similarity it reached in any search. With a rewriter, the case query and every fact statement
    are LLM-rewritten in ONE batched call (cached statements cost nothing). `llm_calls` counts the calls."""
    by_chunk: dict[UUID, dict[str, Any]] = {}
    warnings: set[str] = set()
    # kind, query, weight, k, fact id, statute language restriction, query whose rewrite supplies the text
    searches: list[tuple[str, str, float, int, UUID | None, str | None, str | None]] = []
    if len(facts) > 1:
        whole = case_query(facts)
        searches.append(("case", whole, CASE_QUERY_WEIGHT, CASE_HITS, None, None, None))
    for fact in facts:
        for index, query in enumerate(fact_queries(fact)):
            searches.append(("fact" if index == 0 else "fact_keywords", query, 1.0, HITS_PER_QUERY, fact.id, None, None))
    if language is None:
        # Statutes in the other language than the facts (English facts, Bangla-only Gas Act 2010) are searched
        # on their own, in that language, so same-language sections cannot fill the whole result list.
        for kind, query, weight, k, fact_id, *_ in list(searches):
            if kind in ("case", "fact"):
                searches.append((f"{kind}_other_language", query, weight, k, fact_id,
                                 other_language(query_language(query)), query))
    rewrites: dict[str, Any] = {}
    if rewriter is not None:
        firsts = [q for kind, q, *_ in searches if kind in ("case", "fact")]
        found, calls = await resolve_rewrites(session, rewriter, firsts, case_id)
        rewrites = dict(zip(firsts, found))
        if llm_calls is not None:
            llm_calls[0] += calls
    for kind, query, weight, k, fact_id, restrict, source in searches:
        rewrite = rewrites.get(query) if kind in ("case", "fact") else None
        if restrict is not None:  # one search in the other language: the LLM's rendering of the query, else as typed
            query = _variant_in(rewrites.get(source), restrict, source)
            result = await hybrid_search(session, query=query, embedder=embedder, reranker=reranker,
                                         language=restrict, incident_date=incident_date, k=k,
                                         keyword_fallback=keyword_fallback)
        elif rewrite is not None:
            result, _ = await rewritten_search(
                session, query=query, rewriter=rewriter, embedder=embedder, reranker=reranker,
                language=language, incident_date=incident_date, k=k, keyword_fallback=keyword_fallback,
                rewrite=rewrite)
        else:
            result = await hybrid_search(session, query=query, embedder=embedder, reranker=reranker,
                                         language=language, incident_date=incident_date, k=k,
                                         keyword_fallback=keyword_fallback)
        warnings.update(result.warnings)
        logger.info("analysis.query", extra={
            "event": "analysis.query", "kind": kind, "chars": len(query),
            "variants": len(rewrite.queries) if rewrite is not None else 1,
            "reasons": "rewrite_failed" if rewrite is not None and rewrite.failed else "",
            "sections": ",".join(f"{h.act_title} s.{h.section_number}={h.dense_similarity or 0:.2f}"
                                 for h in result.hits[:3])})
        for rank, hit in enumerate(result.hits, start=1):
            score = hit.rerank_score if hit.rerank_score is not None else (hit.dense_similarity or 0.0)
            entry = by_chunk.setdefault(hit.chunk_id, {"hit": hit, "score": score, "facts": set(), "fused": 0.0})
            entry["score"] = max(entry["score"], score)
            entry["fused"] += weight / (DEFAULT_FUSION.rrf_k + rank)
            if fact_id is not None:
                entry["facts"].add(fact_id)
    ranked = sorted(by_chunk.values(), key=lambda e: (-e["fused"], -e["score"]))
    return ranked, sorted(warnings)


def _verify(draft: AnalysisDraft, chunks: dict, fact_ids: set[UUID], incident_date: date | None,
            retrieved_ids: set[UUID], precedents: bool) -> tuple[list[dict], dict]:
    findings, summary = [], {"findings_in": len(draft.findings), "stripped_not_retrieved": 0,
                             "citations_verified": 0, "citations_failed": 0, "elements_unverified": 0,
                             "fact_links_removed": 0, "quotes_repaired": 0, "quotes_dropped": 0,
                             "scrub_flags": []}
    rejections = summary["rejections"] = []  # content-free: ids, codes and lengths, never quote text
    for finding in draft.findings:
        if finding.chunk_id not in retrieved_ids:
            summary["stripped_not_retrieved"] += 1  # only retrieved text may be cited
            rejections.append({"chunk_id": str(finding.chunk_id), "reason": "chunk_not_retrieved",
                               "quote_chars": len(finding.quote)})
            continue
        chunk_text = chunks.get(finding.chunk_id, {}).get("text", "")
        ref = finding.quote_ref if finding.quote_ref.chunk_id == finding.chunk_id else None
        citation = verify_citation(finding.chunk_id, finding.quote, chunks, incident_date,
                                   segment_hint(chunk_text, ref.sentences) if ref and chunk_text else None)
        summary["citations_verified" if citation.verified else "citations_failed"] += 1
        summary["quotes_repaired"] += any(w.startswith("quote_repaired") for w in citation.warnings)
        summary["quotes_dropped"] += citation.quote is None
        if not citation.verified:
            codes = list(citation.failures)
            if "quote_not_in_source" in codes:
                codes += diagnose_quote(finding.quote, finding.chunk_id, chunks)
            rejections.append({"chunk_id": str(finding.chunk_id), "reason": ",".join(codes),
                               "quote_chars": len(finding.quote), "quote_ref": finding.quote_ref.chunk_id == finding.chunk_id})
        dropped_elements = 0
        elements = []
        for element in finding.elements:
            fact_id, status = element.matched_fact_id, element.status
            if fact_id is not None and fact_id not in fact_ids:
                fact_id, status = None, "missing"
                summary["fact_links_removed"] += 1
            if status == "met" and fact_id is None:
                status = "missing"
            # Only the exact span from the stored provision is kept; an unlocatable quote is dropped.
            located = locate_in_chunk(element.element_quote, chunk_text,
                                      segment_hint(chunk_text, element.element_quote_sentences)) if chunk_text else None
            element_ok = located is not None
            summary["elements_unverified"] += not element_ok
            summary["quotes_repaired"] += bool(located and located.method != "exact")
            summary["quotes_dropped"] += not element_ok
            dropped_elements += not element_ok
            elements.append({"element": scrub(element.element, summary["scrub_flags"], precedents),
                             "element_quote": located.text if located else None, "matched_fact_id": fact_id,
                             "status": status, "verified": element_ok})
        reasons = [scrub(r, summary["scrub_flags"], precedents) for r in finding.reasons]
        verified = citation.verified and all(e["verified"] for e in elements)
        if not citation.verified:
            reasons.append("Citation failed verification: " + ", ".join(citation.failures))
        if dropped_elements:
            reasons.append(f"{dropped_elements} element quote(s) not found in the provision text were removed; "
                           "this finding stays unverified.")
        findings.append({
            "offence_or_claim": scrub(finding.offence_or_claim, summary["scrub_flags"], precedents),
            "section_citation": asdict(citation), "elements": elements,
            "strength": finding.strength if verified else "insufficient",
            "reasons": reasons, "statement_type": "ai_inference",
            "verification": "verified" if verified else "unverified",
        })
    summary["scrub_flags"] = sorted(set(summary["scrub_flags"]))
    return findings, summary


@dataclass(frozen=True)
class AnalysisRun:
    id: UUID
    unchanged: bool = False  # same inputs as the latest version: no model call, no new version
    mode: str = "full"  # full | delta (hearing diff) | unchanged


async def _generate_full(ctx: AIContext, llm, facts, provisions, chunks, incident_date, precedents, cache_input):
    user = build_user_prompt(facts, provisions)
    stats = prompt_stats(facts, provisions, SYSTEM_PROMPT, user)
    logger.info("analysis.prompt", extra={
        "event": "analysis.prompt", "facts": stats["facts"], "provisions": len(provisions),
        "sections": ",".join(f"{p['act']} s.{p['section']}" for p in stats["provisions"]),
        "chunk_ids": ",".join(p["chunk_id"] for p in stats["provisions"]),
        "input_tokens": stats["system_tokens_est"] + stats["user_tokens_est"]})
    # The provisions cleared the relevance bar, so "no findings" is suspicious (a reasoning model cut off or
    # confused): accept= lets the next provider answer too; an answer nobody confirmed is not cached.
    generated = await structured_call(
        ctx, llm, AnalysisDraft, SYSTEM_PROMPT, user, feature="case_analysis",
        prompt_version=PROMPT_VERSION, cache_input=cache_input, budget_seconds=ANALYSIS_BUDGET_SECONDS,
        accept=lambda draft: bool(draft.findings))
    # CPU-bound (quote location); off the event loop so other requests keep moving.
    findings, summary = await asyncio.to_thread(
        _verify, generated.value, chunks, {f.id for f in facts}, incident_date,
        {p.chunk_id for p in provisions}, precedents)
    summary["prompt"] = stats  # saved with the analysis: what was sent (no text), for "why no findings?"
    return generated, findings, summary, generated.value.missing_information


async def _generate_delta(ctx: AIContext, llm, facts, provisions, previous, precedents):
    known = set(previous["fact_ids"])
    current = {f.id for f in facts}
    added = [{"id": str(f.id), "s": " ".join(f.statement.split())[:400]} for f in facts if f.id not in known]
    removed = sorted(str(i) for i in known - current)
    earlier = previous["result"]["findings"]
    prompt = delta_prompt(earlier, added, removed)
    generated = await structured_call(
        ctx, llm, AnalysisDelta, DELTA_SYSTEM, prompt, feature="analysis_delta",
        prompt_version=DELTA_PROMPT_VERSION, cache_input={"previous": str(previous["id"]), "prompt": prompt},
        budget_seconds=ANALYSIS_BUDGET_SECONDS)
    summary = {**previous["result"].get("verification_summary", {}), "mode": "delta"}
    summary["scrub_flags"] = list(summary.get("scrub_flags", []))
    findings = apply_delta(earlier, generated.value, current, {str(p.chunk_id) for p in provisions},
                           lambda r: scrub(r, summary["scrub_flags"], precedents))
    return generated, findings, summary, generated.value.missing_information


PRECEDENT_QUERY_CHARS = 1500


async def _related_precedents(factory: async_sessionmaker[AsyncSession] | None, facts: list[FactInput],
                              embedder: QueryEmbedder,
                              citations: list[tuple[str | None, str | None]],
                              enabled_areas: set[str] | None = None) -> tuple[list[dict], list[str], bool]:
    """Up to 3 approved, re-verified judgments that share an Act + section (and pilot area) with this
    analysis's verified citations (lawyer-only; flag-gated). Optional: any failure leaves the analysis
    unchanged with a warning. The last value is True only when a search actually ran."""
    statutes = cited_statutes(citations)
    areas = areas_of(statutes) & enabled_areas if enabled_areas is not None else areas_of(statutes)
    if factory is None or not areas:
        return [], [], False
    query = " ".join(f.statement for f in facts)[:PRECEDENT_QUERY_CHARS]
    try:
        vector = await asyncio.to_thread(embedder.embed_query, query)
        async with factory() as session:
            found, warnings = await search_precedents(session, query, vector, embedder.model_name,
                                                      embedder.embedding_version, statutes,
                                                      enabled_areas=enabled_areas)
            verified = await verify_precedents(session, found)
    except Exception:  # noqa: BLE001 - precedents are optional; never fail the analysis
        logger.warning("precedents.unavailable", extra={"event": "precedents.unavailable"})
        return [], [UNAVAILABLE_WARNING], False
    return [p.to_dict() for p in verified], warnings, True


async def run_analysis(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    case_id: UUID,
    user_id: UUID,
    incident_date: date | None,
    language: str | None,
    embedder: QueryEmbedder,
    reranker: Reranker,
    llm: LLMChain,
    thresholds: Thresholds,
    trigger: str = "manual",
    trigger_ref_id: UUID | None = None,
    rewriter: QueryRewriter | None = None,
    selection: FactSelection | None = None,
    settings=None,
    precedents_factory: async_sessionmaker[AsyncSession] | None = None,
) -> AnalysisRun:
    settings = settings or Settings()
    async with user_transaction(session_factory, user_id) as session:
        organization_id = await session.scalar(text("SELECT organization_id FROM public.cases WHERE id = :c"),
                                               {"c": case_id})
        all_rows = await facts_repo.facts_for_analysis(session, case_id)
        rows = select_facts(all_rows, selection)
        basis = await latest_hearing_basis(session, case_id, trigger_ref_id if trigger == "hearing_update" else None)
        previous = (await session.execute(text(
            "SELECT a.id, a.version, a.origin, a.fact_ids, a.result, r.input_hash FROM public.case_analyses a "
            "LEFT JOIN public.ai_runs r ON r.id = a.ai_run_id WHERE a.case_id = :c ORDER BY a.version DESC LIMIT 1"),
            {"c": case_id})).mappings().first()
        if organization_id is not None:
            await check_budget(session, organization_id, settings)
    if not all_rows:
        raise AnalysisError(409, "No confirmed facts: confirm or enter facts before running an analysis.")
    if not rows:
        raise AnalysisError(409, "No confirmed facts come from the selected documents or hearings.")
    ctx = AIContext(session_factory, user_id, organization_id, case_id, settings)
    facts = [FactInput(r["id"], r["statement"], r["category"], r["statement_type"], r["fact_status"]) for r in rows]
    fact_hash = facts_hash(rows)
    used_documents = document_ids_of(rows)

    rewrite_scope = UsageScope("query_rewrite", organization_id, case_id, user_id)
    async with user_transaction(session_factory, user_id) as session:
        rewrite_calls = [0]
        with usage_scope(rewrite_scope):
            ranked, retrieval_warnings = await _retrieve(session, facts, embedder, reranker, incident_date, language,
                                                         rewriter=rewriter or get_query_rewriter(),
                                                         llm_calls=rewrite_calls, case_id=case_id)
        await flush(session, rewrite_scope)
        precedents = await judgments_available(session)
    using_reranker = reranker.name != "mock"
    threshold = thresholds.min_rerank_score if using_reranker else thresholds.min_similarity
    # Keyword-only fallback (embedder unavailable): those hits have no cosine score, so a
    # full-text match counts as retrieved; the warning travels with the analysis and the
    # UI labels it.
    keyword_only = KEYWORD_ONLY_WARNING in retrieval_warnings
    statements = {f.id: f.statement for f in facts}

    def keyword_relevant(entry: dict) -> bool:
        hit = entry["hit"]
        return (keyword_only and hit.dense_similarity is None and hit.sparse_rank is not None
                and max(keyword_support(statements[f], hit.text) for f in (entry["facts"] or statements))
                >= KEYWORD_MIN_SHARED_WORDS)

    facts_language = query_language(case_query(facts))
    gated = relevant_entries(ranked, threshold, facts_language, using_reranker)
    relevant = [e for e in ranked if e in gated or keyword_relevant(e)]
    provisions = select_provisions(relevant, facts)
    logger.info("analysis.retrieval", extra={
        "event": "analysis.retrieval", "facts": len(facts), "threshold": round(threshold, 3),
        "reranker": reranker.name, "candidates": len(ranked), "relevant": len(relevant),
        "provisions": len(provisions),
        "sections": ",".join(f"{e['hit'].act_title} s.{e['hit'].section_number}={e['score']:.2f}" for e in ranked[:6]),
        "reasons": ",".join(retrieval_warnings)})
    entry_of = {e["hit"].chunk_id: e for e in relevant}
    retrieved_sources = [{
        "chunk_id": str(e["hit"].chunk_id), "act_title": e["hit"].act_title, "section_number": e["hit"].section_number,
        "language": e["hit"].language, "source_url": e["hit"].source_url, "best_score": round(e["score"], 4),
        "from_fact_ids": sorted(str(f) for f in e["facts"]),
    } for e in (entry_of[p.chunk_id] for p in provisions)]
    selection_json = selection.model_dump(mode="json") if selection and selection.active else None
    input_hash = hashlib.sha256(json.dumps([PROMPT_VERSION, fact_hash, [s["chunk_id"] for s in retrieved_sources],
                                            str(incident_date), selection_json]).encode()).digest()
    # An earlier run that sent provisions to the model and still abstained is re-run, not reused.
    previous_abstained = bool(previous is not None and previous["result"].get("abstain_reason")
                              and previous["result"].get("retrieved_sources"))
    if (trigger == "manual" and previous is not None and previous["origin"] == "ai" and not previous_abstained
            and previous["input_hash"] is not None and bytes(previous["input_hash"]) == input_hash):
        logger.info("analysis.unchanged", extra={"event": "analysis.unchanged", "version": previous["version"]})
        return AnalysisRun(previous["id"], unchanged=True, mode="unchanged")

    warnings = list(retrieval_warnings)
    abstain_reason = None
    findings: list[dict] = []
    missing: list[str] = []
    summary: dict = {}
    provider, model, attempts, mode = "none", None, 0, "full"  # no model call unless a provision is found

    if not provisions:
        best = round(max(e["score"] for e in ranked), 4) if ranked else None
        abstain_reason = (f"insufficient_information: no retrieved provision reached the relevance threshold "
                          f"({'rerank' if using_reranker else 'similarity'} >= {threshold}; best {best}).")
        missing = [NO_PROVISION_MISSING]
    else:
        async with user_transaction(session_factory, user_id) as session:
            chunks = await load_chunks(session, [p.chunk_id for p in provisions])
        if (trigger == "hearing_update" and previous is not None and previous["origin"] == "ai"
                and eligible(previous["result"], {s["chunk_id"] for s in retrieved_sources})):
            mode = "delta"
            generated, findings, summary, raw_missing = await _generate_delta(
                ctx, llm, facts, provisions, previous, precedents)
        else:
            generated, findings, summary, raw_missing = await _generate_full(
                ctx, llm, facts, provisions, chunks, incident_date, precedents, input_hash.hex())
        provider, model, attempts = generated.provider, generated.model, generated.attempts
        warnings.extend(generated.warnings)
        missing = clean_missing([scrub(m, summary["scrub_flags"], precedents) for m in raw_missing],
                                [p.text for p in provisions])
        # Abstain only when no finding has a verified citation. Findings whose element
        # quotes failed are kept, labelled unverified and capped at insufficient.
        if not any(f["section_citation"]["verified"] for f in findings):
            abstain_reason = ("insufficient_information: the model returned no findings." if not findings
                              else "insufficient_information: no finding has a verified citation.")
        logger.info("analysis.verification", extra={
            "event": "analysis.verification", "provider": provider, "model": model, "attempts": attempts,
            "provisions": len(provisions), "findings": len(findings),
            "verified": summary.get("citations_verified"), "failed": summary.get("citations_failed"),
            "stripped": summary.get("stripped_not_retrieved"),
            "reasons": ";".join(r["reason"] for r in summary.get("rejections", []))})

    verified_citations = [(f["section_citation"].get("act_title"), f["section_citation"].get("section"))
                          for f in findings if f["section_citation"].get("verified")]
    related_precedents, precedent_warnings, precedents_searched = await _related_precedents(
        precedents_factory, facts, embedder,
                                                                       verified_citations,
                                                                       set(settings.precedents_areas))
    warnings.extend(precedent_warnings)
    status = "insufficient_information" if abstain_reason else "succeeded"
    result = {
        "findings": findings, "missing_information": missing, "retrieved_sources": retrieved_sources,
        "abstain_reason": abstain_reason,
        # With the precedent search on, judgments live in their own database: the UI says "No precedent in
        # knowledge base" only when that search ran and found nothing, so no "none ingested" note here.
        "precedent_note": "" if precedents or precedents_factory is not None else NO_PRECEDENT_NOTE,
        "verification_summary": summary, "warnings": sorted(set(warnings)), "mode": mode,
        "queries": sum(len(fact_queries(f)) for f in facts) + (len(facts) > 1), "threshold": threshold,
        "precedents": related_precedents, "precedents_searched": precedents_searched,
    }
    async with user_transaction(session_factory, user_id) as session:
        run_id = await session.scalar(text(
            """
            INSERT INTO public.ai_runs (case_id, organization_id, requested_by, run_type, agent, provider, model,
              prompt_version, input_hash, settings, status, attempts, started_at, finished_at)
            VALUES (:c, :o, :u, 'case_analysis', 'case_analyzer', :p, :m, :pv, :h, CAST(:s AS jsonb), :st, :a, now(), now())
            RETURNING id
            """), {"c": case_id, "o": organization_id, "u": user_id, "p": provider, "m": model, "pv": DELTA_PROMPT_VERSION if mode == "delta" else PROMPT_VERSION,
                   "h": input_hash, "s": json.dumps({"incident_date": str(incident_date), "language": language,
                                                     "facts": len(facts), "origin": "ai"}),
                   "st": "succeeded", "a": attempts})
        analysis_id = await session.scalar(text(
            """
            INSERT INTO public.case_analyses (case_id, organization_id, version, supersedes_id, trigger, trigger_ref_id,
              status, fact_set_hash, fact_ids, incident_date, language, provider, origin, result, ai_run_id, created_by,
              hearing_id, hearing_update_id, document_ids, selection)
            VALUES (:c, :o, :v, :sup, :t, :tr, :st, :fh, CAST(:fids AS uuid[]), :d, :l, :p, 'ai',
                    CAST(:r AS jsonb), :run, :u, :hid, :huid, CAST(:docs AS uuid[]), CAST(:sel AS jsonb))
            RETURNING id
            """), {"c": case_id, "o": organization_id, "v": (previous["version"] + 1) if previous else 1,
                   "sup": previous["id"] if previous else None, "t": trigger, "tr": trigger_ref_id, "st": status,
                   "fh": fact_hash, "fids": [f.id for f in facts], "d": incident_date, "l": language,
                   "p": provider, "r": json.dumps(result, default=str, ensure_ascii=False),
                   "run": run_id, "u": user_id, "hid": basis[0] if basis else None,
                   "huid": basis[1] if basis else None, "docs": used_documents,
                   "sel": json.dumps(selection_json) if selection_json else None})
        await write_audit_event(
            session, action="analysis.created", actor_user_id=user_id, actor_role="lawyer",
            object_type="case_analysis", object_id=analysis_id, case_id=case_id, ip_address=None, user_agent=None,
            request_id=None, details={"status": status, "findings": len(findings), "provider": provider,
                                      "version": (previous["version"] + 1) if previous else 1,
                                      "query_rewrite_llm_calls": rewrite_calls[0]},
        )
    return AnalysisRun(analysis_id, mode=mode)


ANALYSIS_FIELDS = """a.id, a.case_id, a.version, a.supersedes_id, a.trigger, a.status, a.fact_set_hash, a.fact_ids,
    a.incident_date, a.provider, a.origin, a.result, a.created_by, a.created_at, a.document_ids, a.selection,
    r.model AS model, COALESCE(a.hearing_id, hu.hearing_id) AS hearing_id,
    COALESCE(a.hearing_update_id, hu.id) AS hearing_update_id"""
# Rows made by a hearing update before provenance was stored take their hearing from trigger_ref_id.
ANALYSIS_FROM = """public.case_analyses a LEFT JOIN public.ai_runs r ON r.id = a.ai_run_id
    LEFT JOIN public.hearing_updates hu ON hu.id = a.trigger_ref_id AND a.trigger = 'hearing_update'"""


async def provenance_for(session: AsyncSession, case_id: UUID, row: dict, now: CurrentState | None = None,
                         labels: dict | None = None) -> dict:
    """The Provenance payload of one analysis row (also the basis a strategy version shows)."""
    now = now or await current_state(session, case_id)
    labels = labels if labels is not None else await hearing_labels(session, case_id)
    reasons = outdated_reasons(row["fact_set_hash"], row["selection"], row["hearing_update_id"],
                               row["created_at"], now, row["document_ids"])
    hearing = labels.get(row["hearing_id"])
    return {
        "hearing": {"id": row["hearing_id"], **hearing} if hearing else None,
        "fact_count": len(row["fact_ids"]), "facts_hash": row["fact_set_hash"],
        "documents": await document_names(session, case_id, list(row["document_ids"] or [])),
        "provider": row["provider"], "model": row.get("model"), "selection": row["selection"],
        "outdated": bool(reasons), "outdated_reasons": reasons, "legacy_mock": row["origin"] == "ai_mock",
    }


def to_out(row: dict, provenance: dict | None = None) -> dict:
    result = row["result"]
    out = {**{k: row[k] for k in ("id", "case_id", "version", "supersedes_id", "trigger", "status", "fact_set_hash",
                                  "fact_ids", "incident_date", "provider", "origin", "created_by", "created_at")},
           "findings": result["findings"], "missing_information": result["missing_information"],
           "retrieved_sources": result["retrieved_sources"], "abstain_reason": result["abstain_reason"],
           "precedent_note": result["precedent_note"], "verification_summary": result["verification_summary"],
           "warnings": result["warnings"], "mode": result.get("mode", "full"),
           "precedents": result.get("precedents", []),
           "precedents_searched": result.get("precedents_searched", False)}
    return {**out, "provenance": provenance} if provenance is not None else out


async def get_analysis(session: AsyncSession, case_id: UUID, version: int | None = None) -> dict | None:
    query = f"SELECT {ANALYSIS_FIELDS} FROM {ANALYSIS_FROM} WHERE a.case_id = :c" + (
        " AND a.version = :v" if version is not None else "") + " ORDER BY a.version DESC LIMIT 1"
    row = (await session.execute(text(query), {"c": case_id, "v": version})).mappings().first()
    return dict(row) if row else None


async def get_analysis_by_id(session: AsyncSession, case_id: UUID, analysis_id: UUID) -> dict | None:
    row = (await session.execute(text(f"SELECT {ANALYSIS_FIELDS} FROM {ANALYSIS_FROM} "
                                      "WHERE a.case_id = :c AND a.id = :i"),
                                 {"c": case_id, "i": analysis_id})).mappings().first()
    return dict(row) if row else None


async def get_analysis_out(session: AsyncSession, case_id: UUID, version: int | None = None,
                           analysis_id: UUID | None = None) -> dict | None:
    row = (await get_analysis_by_id(session, case_id, analysis_id) if analysis_id
           else await get_analysis(session, case_id, version))
    return to_out(row, await provenance_for(session, case_id, row)) if row else None


async def list_versions(session: AsyncSession, case_id: UUID) -> list[dict]:
    rows = await session.execute(text(
        f"SELECT {ANALYSIS_FIELDS}, jsonb_array_length(a.result->'findings') AS findings "
        f"FROM {ANALYSIS_FROM} WHERE a.case_id = :c ORDER BY a.version DESC"), {"c": case_id})
    now, labels = await current_state(session, case_id), await hearing_labels(session, case_id)
    out = []
    for r in rows.mappings():
        reasons = outdated_reasons(r["fact_set_hash"], r["selection"], r["hearing_update_id"], r["created_at"], now,
                                   r["document_ids"])
        out.append({"id": r["id"], "version": r["version"], "status": r["status"], "fact_set_hash": r["fact_set_hash"],
                    "provider": r["provider"], "model": r["model"], "origin": r["origin"], "findings": r["findings"],
                    "hearing_number": (labels.get(r["hearing_id"]) or {}).get("number"),
                    "outdated": bool(reasons), "created_at": r["created_at"]})
    return out


def compare_analyses(base: dict, target: dict) -> dict:
    """Findings added/removed/changed (strength) and missing-information items between two versions."""
    old = {f["offence_or_claim"]: f["strength"] for f in base["result"]["findings"]}
    new = {f["offence_or_claim"]: f["strength"] for f in target["result"]["findings"]}
    old_missing, new_missing = base["result"]["missing_information"], target["result"]["missing_information"]
    return {"base_version": base["version"], "target_version": target["version"],
            "added": sorted(new.keys() - old.keys()), "removed": sorted(old.keys() - new.keys()),
            "changed": [{"offence_or_claim": k, "before": old[k], "after": new[k]}
                        for k in sorted(old.keys() & new.keys()) if old[k] != new[k]],
            "missing_added": [m for m in new_missing if m not in old_missing],
            "missing_removed": [m for m in old_missing if m not in new_missing]}
