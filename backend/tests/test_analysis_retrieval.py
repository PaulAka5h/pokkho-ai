"""Analysis retrieval: the whole-case query leads, so the offence provision beats a section one fact resembles.

Search is faked (no DB, no embedder): it answers by query text the way the real index did in the local
e5 runs (a single fact about a police statement found CrPC s.162; the whole cheque case found NI Act s.138).
Cheque provisions are the verbatim corpus chunks; the gas-case provisions are SAMPLE_DATA_NOT_REAL_LAW.
"""

import asyncio
from types import SimpleNamespace
from uuid import UUID, uuid4

from app.case_analysis import service
from app.case_analysis.analyzer import FactInput, build_user_prompt, select_provisions
from app.rag.search.retrieval import SearchResult
from tests.test_cheque_dishonour_regression import ACT, RULE_ID, RULE_TEXT, SAMPLE

PROCEDURE = UUID(int=11)
LOOSE = UUID(int=12)


def hit(chunk_id, title, section, text, similarity):
    return SimpleNamespace(chunk_id=chunk_id, canonical_section_id=chunk_id, act_title=title, section_number=section,
                           text=text, language="en", dense_similarity=similarity, rerank_score=None, sparse_rank=None)


def facts(*statements):
    return [FactInput(uuid4(), s, "event", "document_says", "undisputed") for s in statements]


def fake_search(rows, case_hits, by_keyword, default):
    """The whole-case query gets `case_hits`; otherwise the first rule whose keyword occurs in the query."""
    async def search(session, *, query, k, **kwargs):
        if query == service.case_query(rows):
            return SearchResult(case_hits[:k], [], "mock", "m", 1)
        for keyword, hits in by_keyword:
            if keyword in query.lower():
                return SearchResult(hits[:k], [], "mock", "m", 1)
        return SearchResult(default[:k], [], "mock", "m", 1)
    return search


def patch(monkeypatch, search):
    monkeypatch.setattr(service, "hybrid_search", search)


def retrieve(rows):
    ranked, _ = asyncio.run(service._retrieve(None, rows, None, None, None, None, rewriter=None))
    return ranked


def test_case_query_covers_every_fact_within_the_search_limit():
    rows = facts(*[f"fact number {i} " + "word " * 80 for i in range(12)])
    query = service.case_query(rows)
    assert len(query) <= service.CASE_QUERY_CHARS
    assert all(f"fact number {i}" in query for i in range(12))  # each fact keeps its share


def test_cheque_case_puts_ni_act_s138_first_and_into_the_prompt(monkeypatch):
    offence = hit(RULE_ID, ACT, "138", RULE_TEXT, 0.832)
    police_statement = hit(PROCEDURE, "The Code of Criminal Procedure, 1898", "162", "Statements to police.", 0.840)
    neutral = hit(uuid4(), "SAMPLE_DATA_NOT_REAL_LAW Act", "9", "Unrelated text.", 0.70)
    rows = facts(f"{SAMPLE}The cheque was returned unpaid for insufficient funds and a legal notice was sent.",
                 f"{SAMPLE}The accused made no payment within thirty days of the notice.",
                 f"{SAMPLE}The police recorded the statement of the complainant during inquiry.")
    patch(monkeypatch, fake_search(rows, [offence, police_statement],
                                   [("police recorded", [police_statement, offence]),
                                    ("no payment", [offence, neutral]),
                                    ("cheque", [offence, police_statement])], [neutral]))
    ranked = retrieve(rows)
    assert ranked[0]["hit"].section_number == "138"  # per-fact scores alone would put s.162 (0.840) first
    provisions = select_provisions(ranked, rows)
    prompt = build_user_prompt(rows, provisions)
    assert f'act="{ACT}" section="138"' in prompt and "is returned by the bank unpaid" in prompt


def test_gas_case_ranks_the_case_provisions_above_a_single_procedural_hit(monkeypatch):
    accused_exam = hit(LOOSE, "SAMPLE_DATA_NOT_REAL_LAW Code of Criminal Procedure", "342", "Power to examine the accused.", 0.86)
    causing = hit(uuid4(), "SAMPLE_DATA_NOT_REAL_LAW Penal Code", "285", "Negligent conduct with respect to explosive matter.", 0.83)
    gas_act = hit(uuid4(), "SAMPLE_DATA_NOT_REAL_LAW Gas Act", "12", "Unsafe handling of gas cylinders.", 0.82)
    rows = facts("SAMPLE_DATA_NOT_REAL_LAW: A gas cylinder exploded in a shop and three persons were injured.",
                 "SAMPLE_DATA_NOT_REAL_LAW: The shopkeeper stored the cylinders without a licence.",
                 "SAMPLE_DATA_NOT_REAL_LAW: The accused was examined by the court and denied the charge.")
    neutral = hit(uuid4(), "SAMPLE_DATA_NOT_REAL_LAW Act", "9", "Unrelated text.", 0.70)
    patch(monkeypatch, fake_search(rows, [causing, gas_act],  # the one fact about the court hearing finds CrPC
                                   [("examined by the court", [accused_exam, neutral]),  # s.342 at 0.86, the top
                                    ("gas cylinder exploded", [causing, gas_act]),  # similarity of all
                                    ("cylinders", [gas_act, causing])], [neutral]))
    ranked = retrieve(rows)
    titles = [(e["hit"].act_title.split("SAMPLE_DATA_NOT_REAL_LAW ")[1], e["hit"].section_number) for e in ranked]
    assert titles[:2] == [("Penal Code", "285"), ("Gas Act", "12")] and ("Code of Criminal Procedure", "342") in titles
    sent = {(p.act_title, p.section) for p in select_provisions(ranked, rows)}
    assert {("SAMPLE_DATA_NOT_REAL_LAW Penal Code", "285"), ("SAMPLE_DATA_NOT_REAL_LAW Gas Act", "12")} <= sent


def test_the_relevance_gate_still_uses_the_best_similarity_not_the_fused_rank(monkeypatch):
    weak = hit(uuid4(), "SAMPLE_DATA_NOT_REAL_LAW Act", "1", "text", 0.40)
    rows = facts("SAMPLE_DATA_NOT_REAL_LAW: one", "SAMPLE_DATA_NOT_REAL_LAW: two")
    patch(monkeypatch, fake_search(rows, [weak], [], [weak]))
    ranked = retrieve(rows)
    assert ranked[0]["score"] == 0.40 and ranked[0]["fused"] > 0  # fused is the order; score is the gate
