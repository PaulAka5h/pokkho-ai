"""English facts, Bangla-only statute (the Gas Act 2010 exists only in Bangla): the Bangla rewrite variant
finds it, and its best similarity (not the English query's lower one) is what the relevance gate sees.

Search and the rewriting LLM are fakes. The similarities are what multilingual-e5-small gave offline
(English facts against the Gas Act's Bangla sections ~0.81; the Bangla variant ~0.87; gate 0.82).
The provision text is verbatim from the scraped bdlaws.minlaw.gov.bd data (act 1052, section 17).
"""

import asyncio
import json
import re
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

from app.case_analysis import service
from app.case_analysis.analyzer import FactInput, build_user_prompt, select_provisions
from app.rag.search import retrieval
from app.rag.search.query_rewrite import BATCH_SYSTEM, QueryRewriter
from app.rag.search.retrieval import SearchResult
from tests.test_cheque_dishonour_regression import ACT, RULE_ID, RULE_TEXT

GAS_TEXT = (Path(__file__).parent / "case_analysis_fixtures" / "gas_act_2010_s17_bn.txt").read_text(encoding="utf-8")
GAS_ACT, GAS_ID = "বাংলাদেশ গ্যাস আইন, ২০১০", UUID(int=21)
GATE = 0.82  # DEFAULT_MIN_SIMILARITY["e5_small_onnx"]
BANGLA = re.compile(r"[ঀ-৿]")
SAMPLE = "SAMPLE_DATA_NOT_REAL_LAW: "


def hit(chunk_id, title, section, text, similarity):
    return SimpleNamespace(chunk_id=chunk_id, canonical_section_id=chunk_id, act_title=title, section_number=section,
                           text=text, language="bn" if BANGLA.search(text) else "en", dense_similarity=similarity,
                           rerank_score=None, sparse_rank=None, alternates=[])


class Rewriting:
    """The batch rewrite: every statement gets a Bangla variant, an English one and keywords."""

    model = "fake"

    def __init__(self, bangla):
        self.bangla = bangla

    def complete_json(self, system, user, schema_name, schema):
        assert system == BATCH_SYSTEM
        item = {"bangla": self.bangla, "english": "legal provision", "keywords": ["offence", "punishment"]}
        return json.dumps({"items": [item for _ in json.loads(user)]})


def run(rows, search, bangla):
    import app.case_analysis.service as svc

    async def fake(session, *, query, k, **kwargs):
        return SearchResult(search(query)[:k], [], "mock", "m", 1)

    original = (svc.hybrid_search, retrieval.hybrid_search)
    svc.hybrid_search = retrieval.hybrid_search = fake
    try:
        ranked, _ = asyncio.run(svc._retrieve(None, rows, None, None, None, None, rewriter=QueryRewriter(Rewriting(bangla))))
    finally:
        svc.hybrid_search, retrieval.hybrid_search = original
    return ranked


def facts(*statements):
    return [FactInput(uuid4(), SAMPLE + s, "event", "document_says", "undisputed") for s in statements]


GAS_FACTS = facts("The accused made an illegal connection to the gas distribution pipeline of the company.",
                  "The accused used gas through the illegal connection with the meter bypassed.",
                  "Officers seized the pipes, regulator and burner used for the illegal connection.")


def test_gas_illegal_connection_facts_send_the_gas_act_2010_to_the_prompt():
    gas = hit(GAS_ID, GAS_ACT, "১৭", GAS_TEXT, 0.811)  # as the English query scores it
    gas_bangla = hit(GAS_ID, GAS_ACT, "১৭", GAS_TEXT, 0.873)  # as the Bangla variant scores it
    noise = hit(uuid4(), "The Smoke-Nuisances Act, 1905", "9", "Powers of Inspectors.", 0.825)
    english_noise = hit(uuid4(), "The Explosives Act, 1884", "7", "Power to make rules.", 0.84)

    def search(query):
        return [gas_bangla] if BANGLA.search(query) else [english_noise, noise, gas]

    ranked = run(GAS_FACTS, search, bangla="অবৈধ গ্যাস সংযোগ, গ্যাস চুরি, পাইপলাইন ক্ষতি, দণ্ড")
    top = next(e for e in ranked if e["hit"].act_title == GAS_ACT)
    assert top["score"] == 0.873 > GATE  # the English query alone left it at 0.811, below the gate
    relevant = [e for e in ranked if e["score"] >= GATE]
    prompt = build_user_prompt(GAS_FACTS, select_provisions(relevant, GAS_FACTS))
    assert f'act="{GAS_ACT}" section="১৭"' in prompt and "পাইপলাইন, মিটার, রেগুলেটর" in prompt
    assert GAS_ACT in [e["hit"].act_title for e in ranked[:3]]


def test_cheque_facts_still_send_ni_act_s138():
    offence = hit(RULE_ID, ACT, "138", RULE_TEXT, 0.832)
    other = hit(uuid4(), "The Code of Criminal Procedure, 1898", "162", "Statements to police.", 0.84)
    rows = facts("The cheque was returned unpaid for insufficient funds and a legal notice was sent.",
                 "The accused made no payment within thirty days of the notice.")
    ranked = run(rows, lambda query: [other, offence] if "police" in query else [offence, other], bangla="চেক প্রত্যাখ্যান")
    assert ranked[0]["hit"].section_number == "138"
    prompt = build_user_prompt(rows, select_provisions([e for e in ranked if e["score"] >= 0.82], rows))
    assert f'act="{ACT}" section="138"' in prompt


def test_english_sections_cannot_crowd_a_bangla_only_act_out_of_the_prompt():
    english = [{"hit": hit(uuid4(), f"SAMPLE_DATA_NOT_REAL_LAW English Act {i}", str(i), f"Rule {i} about gas.", 0.86)}
               for i in range(10)]  # ten relevant English sections rank ahead of the Bangla one
    gas = {"hit": hit(GAS_ID, GAS_ACT, "১৭", GAS_TEXT, 0.84)}
    chosen = select_provisions([*english, gas], GAS_FACTS)
    assert len(chosen) == 8 and GAS_ID in [p.chunk_id for p in chosen]
    assert [p.chunk_id for p in chosen[:-1]] == [e["hit"].chunk_id for e in english[:7]]  # relevance order kept
    assert chosen[-1].chunk_id == GAS_ID
    only_english = select_provisions(english, GAS_FACTS)  # nothing Bangla to reserve for: unchanged
    assert [p.chunk_id for p in only_english] == [e["hit"].chunk_id for e in english[:8]]


def run_by_language(rows, search, rewriter=None):
    """_retrieve with a fake hybrid_search that honours the `language` restriction."""
    import app.case_analysis.service as svc

    async def fake(session, *, query, k, language=None, **kwargs):
        return SearchResult(search(query, language)[:k], [], "mock", "m", 1)

    original = (svc.hybrid_search, retrieval.hybrid_search)
    svc.hybrid_search = retrieval.hybrid_search = fake
    try:
        ranked, _ = asyncio.run(svc._retrieve(None, rows, None, None, None, None, rewriter=rewriter))
    finally:
        svc.hybrid_search, retrieval.hybrid_search = original
    return ranked


def english_facts_search(query, language):
    english = [hit(uuid4(), f"SAMPLE_DATA_NOT_REAL_LAW English Act {i}", str(i), f"Rule {i} about the pipeline.", 0.86)
               for i in range(10)]
    gas = hit(GAS_ID, GAS_ACT, "১৭", GAS_TEXT, 0.811)  # an English query scores the Bangla Gas Act this low
    return [h for h in [*english, gas] if language in (None, h.language)]


def test_english_gas_facts_rank_the_bangla_only_gas_act_in_the_top_5_without_any_rewrite():
    from app.case_analysis import service as svc

    ranked = run_by_language(GAS_FACTS, english_facts_search)  # no rewriter: the LLM is down or rate limited
    assert GAS_ACT in [e["hit"].act_title for e in ranked[:5]]
    entry = next(e for e in ranked if e["hit"].act_title == GAS_ACT)
    assert entry["score"] < GATE and svc.passes_gate(entry, GATE, "en", using_reranker=False)  # cross-language gate
    assert not svc.passes_gate(entry, GATE, "bn", using_reranker=False)  # same language: the normal gate
    assert not svc.passes_gate(entry, GATE, "en", using_reranker=True)  # cross-encoder scores: no margin


def bangla_aware_search(query, language):
    """The Gas Act scores 0.873 for a Bangla query and 0.811 for an English one; English Acts score 0.86."""
    gas_score = 0.873 if BANGLA.search(query) else 0.811
    english = [hit(uuid4(), f"SAMPLE_DATA_NOT_REAL_LAW English Act {i}", str(i), f"Rule {i} about the pipeline.", 0.86)
               for i in range(10)]
    gas = hit(GAS_ID, GAS_ACT, "১৭", GAS_TEXT, gas_score)
    return [h for h in [*english, gas] if language in (None, h.language)]


def test_gas_facts_send_the_gas_act_to_the_prompt_when_the_llm_renders_the_query_in_bangla():
    from app.case_analysis import service as svc

    ranked = run_by_language(GAS_FACTS, bangla_aware_search, QueryRewriter(Rewriting("অবৈধ গ্যাস সংযোগ")))
    relevant = svc.relevant_entries(ranked, GATE, "en", using_reranker=False)
    assert GAS_ACT in [e["hit"].act_title for e in relevant]
    prompt = build_user_prompt(GAS_FACTS, select_provisions(relevant, GAS_FACTS))
    assert f'act="{GAS_ACT}" section="১৭"' in prompt


def test_the_other_language_search_uses_the_llm_rendering_when_there_is_one():
    seen = []

    def search(query, language):
        seen.append((language, bool(BANGLA.search(query))))
        return english_facts_search(query, language)

    run_by_language(GAS_FACTS, search, QueryRewriter(Rewriting("অবৈধ গ্যাস সংযোগ")))
    assert (None, False) in seen and ("bn", True) in seen and ("bn", False) not in seen  # Bangla text, bn statutes


def test_bangla_facts_reach_an_english_only_act_and_a_language_filter_adds_no_extra_search():
    bangla_facts = [FactInput(uuid4(), text, "event", "document_says", "undisputed")  # real facts carry no label
                    for text in ("অভিযুক্ত অবৈধ গ্যাস সংযোগ দিয়েছে এবং মিটার বাইপাস করেছে।", "পাইপলাইন থেকে গ্যাস ব্যবহার করা হয়েছে।")]
    english_act = hit(uuid4(), "SAMPLE_DATA_NOT_REAL_LAW English Act", "5", "Rule about gas.", 0.80)
    calls = []

    def search(query, language):
        calls.append(language)
        return [h for h in [english_act] if language in (None, h.language)]

    ranked = run_by_language(bangla_facts, search)
    assert ranked and ranked[0]["hit"].language == "en" and "en" in calls
    import app.case_analysis.service as svc
    assert svc.query_language("অবৈধ গ্যাস") == "bn" and svc.query_language("illegal gas 123") == "en"
