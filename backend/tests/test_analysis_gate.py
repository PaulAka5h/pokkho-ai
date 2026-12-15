"""The relevance gate keeps a cheque case from receiving every Finance Act (cosine scores crowd 0.80-0.88)."""

from types import SimpleNamespace
from uuid import uuid4

from app.case_analysis import service as svc
from app.case_analysis.analyzer import build_user_prompt, select_provisions
from tests.test_analysis_cross_language import BANGLA, GATE, hit
from tests.test_cheque_dishonour_regression import ACT, RULE_ID, RULE_TEXT


def entry(chunk_id, title, section, text, score):
    chosen = hit(chunk_id, title, section, text, score)
    chosen.section_number = section
    return {"hit": chosen, "score": score, "facts": set(), "fused": score}


def cheque_ranked():
    finance = [entry(uuid4(), f"The Finance Act, {year}", "12", f"Duty on item {year}.", score)
               for year, score in ((1992, 0.83), (2004, 0.826), (2009, 0.824), (2011, 0.822))]
    bangla_no_section = [entry(uuid4(), "সিটি কর্পোরেশন আইন, ২০০৯", None, "সিটি কর্পোরেশনের কর আরোপের ক্ষমতা।", 0.85),
                         entry(uuid4(), "ওয়াসা আইন, ১৯৯৬", "None", "ওয়াসার জলকর আদায়।", 0.84)]
    return [entry(RULE_ID, ACT, "138", RULE_TEXT, 0.88),
            entry(uuid4(), ACT, "84", "Cheque payable otherwise than on demand.", 0.86),
            *bangla_no_section, *finance]


def test_cheque_facts_keep_ni_act_s138_and_drop_finance_acts_and_unnumbered_chunks():
    relevant = svc.relevant_entries(cheque_ranked(), GATE, "en", using_reranker=False)
    titles = [e["hit"].act_title for e in relevant]
    assert {e["hit"].section_number for e in relevant} == {"138", "84"}
    assert not any("Finance Act" in t for t in titles) and ACT in titles
    assert all(e["hit"].section_number not in (None, "None") for e in relevant)
    facts = [SimpleNamespace(id=uuid4(), statement="The cheque was dishonoured for insufficient funds.",
                             statement_type="document_says", category="event", fact_status="undisputed")]
    prompt = build_user_prompt(facts, select_provisions(relevant, facts))
    assert f'act="{ACT}" section="138"' in prompt and "Finance Act" not in prompt


def test_at_most_two_other_language_hits_and_only_within_0_02_of_the_best_same_language_score():
    english = entry(uuid4(), "The Explosives Act, 1884", "5", "Licence for gas.", 0.86)
    close = [entry(uuid4(), f"গ্যাস আইন {i}", str(i), f"গ্যাস ধারা {i}", 0.85 - i * 0.001) for i in range(4)]
    far = entry(uuid4(), "সিটি কর্পোরেশন আইন", "9", "কর আরোপ", 0.83)  # 0.03 below: too far
    relevant = svc.relevant_entries([english, *close, far], GATE, "en", using_reranker=False)
    others = [e for e in relevant if BANGLA.search(e["hit"].text)]
    assert len(others) == 2 and far not in relevant and english in relevant


def test_without_any_same_language_hit_the_cross_language_margin_still_decides():
    gas = entry(uuid4(), "বাংলাদেশ গ্যাস আইন, ২০১০", "১৭", "অবৈধ সংযোগ", 0.811)
    assert svc.relevant_entries([gas], GATE, "en", using_reranker=False) == [gas]


def test_a_real_reranker_keeps_the_absolute_gate_only():
    ranked = cheque_ranked()
    kept = svc.relevant_entries(ranked, 0.5, "en", using_reranker=True)
    assert len(kept) == 6 and all(e["hit"].section_number not in (None, "None") for e in kept)  # unnumbered still dropped
