"""Regression: cheque-dishonour facts must give a verified NI Act s.138 finding (no DB, mocked LLM).

The provision texts are verbatim copies of the approved corpus chunks of s.138 (real statute text, with
the footnote numbers and "[* * *]" markers of the published Act). The facts are SAMPLE_DATA_NOT_REAL_LAW.
The mocked model answers the way a hosted model does: it copies the rule across the footnote lines and
drops the editorial markers. Verification is the real code path (analyzer prompt -> AnalysisDraft -> _verify).
"""

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

from app.ai.llm import LLMChain
from app.ai.structured import generate_structured
from app.case_analysis.analyzer import FactInput, build_user_prompt, select_provisions
from app.case_analysis.schemas import AnalysisDraft
from app.case_analysis.service import _verify
from app.rag.quote_locator import locate_quote
from app.rag.verifier import diagnose_quote

FIXTURES = Path(__file__).parent / "case_analysis_fixtures"
RULE_TEXT = (FIXTURES / "ni_act_s138_rule_chunk.txt").read_text(encoding="utf-8")
TAIL_TEXT = (FIXTURES / "ni_act_s138_tail_chunk.txt").read_text(encoding="utf-8")
ACT = "The Negotiable Instruments Act, 1881"
SECTION = UUID("773939aa-0f43-5830-9e07-16aa4dbf90c1")
RULE_ID, TAIL_ID, BN_ID = (UUID(int=1), UUID(int=2), UUID(int=3))

SAMPLE = "SAMPLE_DATA_NOT_REAL_LAW: "
FACTS = [FactInput(uuid4(), SAMPLE + text, "act_or_omission", "document_says", "confirmed") for text in (
    "The accused issued a cheque of BDT 1,500,000 dated 10 January 2023 to the complainant for a loan.",
    "The cheque was presented to the bank within its validity and returned unpaid for insufficient funds.",
    "The complainant gave a written legal notice to the accused within thirty days of the bank's information.",
    "The accused made no payment within thirty days of receiving the legal notice.",
    "The complainant is the payee of the cheque.")]


def hit(chunk_id, text, language="en"):
    return SimpleNamespace(chunk_id=chunk_id, act_title=ACT, section_number="138", text=text,
                           canonical_section_id=SECTION, language=language)


def chunk_row(text, language="en"):
    return {"text": text, "title": ACT, "section_number": "138", "language": language, "source_url": None,
            "section_status": "unknown", "source_status": "unknown", "effective_from": None, "effective_to": None,
            "review_status": "approved", "is_current": True}


def test_every_relevant_chunk_of_a_section_is_sent_but_not_its_other_language():
    # The tail chunk (sub-sections 1A, 2, 3) outranks the chunk holding the offence and the provisos.
    entries = [{"hit": hit(TAIL_ID, TAIL_TEXT)}, {"hit": hit(RULE_ID, RULE_TEXT)},
               {"hit": hit(BN_ID, "ধারা ১৩৮ (বাংলা)", language="bn")}]
    chosen = select_provisions(entries, FACTS)
    assert [p.chunk_id for p in chosen] == [TAIL_ID, RULE_ID]


def mocked_model(system, user, schema_name, schema) -> str:
    """A realistic structured answer for the provisions in the prompt (copies the rule, skips footnote lines)."""
    assert schema_name == "AnalysisDraft" and f'chunk_id="{RULE_ID}"' in user
    prompt_ids = re.findall(r'<provision chunk_id="([^"]+)"', user)
    assert str(RULE_ID) in prompt_ids
    rule_numbers = [int(n) for n in re.findall(r"\[S(\d+)\] (?:\[\(1\)\] Where any cheque|\[\* \* \*\] is returned)", user)]
    element = lambda text, numbers, fact, status="met": {  # noqa: E731
        "element": text[:60], "element_quote": text, "element_quote_sentences": numbers,
        "matched_fact_id": str(FACTS[fact].id) if fact is not None else None, "status": status}
    finding = {
        "offence_or_claim": "Dishonour of cheque for insufficiency of funds (s.138)",
        "chunk_id": str(RULE_ID),
        "quote": ("Where any cheque drawn by a person on an account maintained by him with a banker for payment "
                  "of any amount of money to another person from out of that account is returned by the bank "
                  "unpaid, either because of the amount of money standing to the credit of that account is "
                  "insufficient to honour the cheque"),
        "quote_ref": {"chunk_id": str(RULE_ID), "sentences": rule_numbers},
        "elements": [
            element("the cheque has been presented to the bank within a period of six months from the date "
                    "on which it is drawn or within the period of its validity, whichever is earlier", [11], 1),
            element("makes a demand for the payment of the said amount of money by giving a notice, in writing, "
                    "to the drawer of the cheque, within thirty days of the receipt of information by him from "
                    "the bank regarding the return of the cheque as unpaid", [12, 14], 2),
            element("within thirty days", [14], 2),  # short, and it crosses a footnote number in the source
            element("the drawer of such cheque fails to make the payment of the said amount of money to the "
                    "payee or, as the case may be, to the holder in due course of the cheque, within thirty days "
                    "of the receipt of the said notice", [15, 17], 3),
        ],
        "strength": "strong",
        "reasons": ["The facts state an unpaid cheque, a written notice and no payment within thirty days."],
    }
    return json.dumps({"findings": [finding], "missing_information": ["Date the notice was served"]})


@dataclass
class ScriptedProvider:
    provider: str = "groq"
    model: str = "openai/gpt-oss-120b"

    def complete_json(self, system, user, schema_name, schema):
        return mocked_model(system, user, schema_name, schema)


def test_cheque_dishonour_facts_give_a_verified_s138_finding():
    entries = [{"hit": hit(RULE_ID, RULE_TEXT)}, {"hit": hit(TAIL_ID, TAIL_TEXT)}]
    provisions = select_provisions(entries, FACTS)
    prompt = build_user_prompt(FACTS, provisions)
    assert "Where any cheque drawn by a person" in prompt

    generated = asyncio.run(generate_structured(LLMChain([ScriptedProvider()]), AnalysisDraft, "system", prompt))
    chunks = {RULE_ID: chunk_row(RULE_TEXT), TAIL_ID: chunk_row(TAIL_TEXT)}
    findings, summary = _verify(generated.value, chunks, {f.id for f in FACTS}, None,
                                {p.chunk_id for p in provisions}, False)

    verified = [f for f in findings if f["section_citation"]["verified"]
                and "negotiable" in f["section_citation"]["act_title"].lower()
                and f["section_citation"]["section"] == "138"]
    assert len(verified) >= 1, summary["rejections"]
    (finding,) = verified
    assert finding["verification"] == "verified" and finding["strength"] == "strong"
    assert all(e["verified"] for e in finding["elements"])
    assert summary["citations_failed"] == 0 and summary["rejections"] == []
    assert finding["section_citation"]["quote"] in RULE_TEXT  # the stored quote is an exact source span


def test_a_quote_from_the_wrong_provision_is_still_rejected_and_diagnosed():
    draft = json.loads(mocked_model("s", build_user_prompt(FACTS, select_provisions(
        [{"hit": hit(RULE_ID, RULE_TEXT)}], FACTS)), "AnalysisDraft", {}))
    draft["findings"][0]["chunk_id"] = draft["findings"][0]["quote_ref"]["chunk_id"] = str(TAIL_ID)
    chunks = {RULE_ID: chunk_row(RULE_TEXT), TAIL_ID: chunk_row(TAIL_TEXT)}
    findings, summary = _verify(AnalysisDraft.model_validate(draft), chunks, {f.id for f in FACTS}, None,
                                {RULE_ID, TAIL_ID}, False)
    assert not findings[0]["section_citation"]["verified"]  # abstain stays for a genuinely unverified citation
    assert "quote_belongs_to_another_provision" in summary["rejections"][0]["reason"]
    assert SAMPLE not in json.dumps(summary["rejections"])  # ids, codes and lengths only


def test_invented_quote_is_not_found():
    assert locate_quote("The drawer shall be imprisoned for ten years without trial", RULE_TEXT) is None
    assert diagnose_quote("anything...", RULE_ID, {RULE_ID: chunk_row(RULE_TEXT)}) == ["quote_has_ellipsis"]


def test_editorial_markers_are_ignored_but_wording_is_not():
    for quote in ("within thirty days", "within thirty days of the receipt of the said notice"):
        located = locate_quote(quote, RULE_TEXT)
        assert located is not None and located.text in RULE_TEXT
    assert locate_quote("within sixty days of the receipt", RULE_TEXT) is None


def test_prompt_contains_ni_act_s138_and_its_stats_carry_no_text():
    from app.case_analysis.analyzer import SYSTEM_PROMPT, prompt_stats

    provisions = select_provisions([{"hit": hit(RULE_ID, RULE_TEXT)}, {"hit": hit(TAIL_ID, TAIL_TEXT)}], FACTS)
    prompt = build_user_prompt(FACTS, provisions)
    assert f'<provision chunk_id="{RULE_ID}" act="{ACT}" section="138">' in prompt
    assert "is returned by the bank unpaid" in prompt  # the offence text itself, not only a heading
    stats = prompt_stats(FACTS, provisions, SYSTEM_PROMPT, prompt)
    assert stats["facts"] == 5 and [p["section"] for p in stats["provisions"]] == ["138", "138"]
    assert stats["provisions"][0]["chunk_id"] == str(RULE_ID) and stats["user_tokens_est"] > 500
    dumped = json.dumps(stats)
    assert SAMPLE not in dumped and "cheque" not in dumped.lower().replace("negotiable", "")  # ids, titles, counts
