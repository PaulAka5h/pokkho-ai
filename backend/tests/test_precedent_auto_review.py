"""Automated precedent review checks (SAMPLE_DATA_NOT_REAL_LAW)."""

from datetime import date

from app.precedents.auto_review import complete_sentence, failures

GOOD = {"areas": ["land"], "full_text": "SAMPLE_DATA_NOT_REAL_LAW pre-emption", "case_number": "CIVIL APPEAL No. 1 of 2000",
        "bench": ["A Sample"], "judgment_date": date(2001, 1, 1), "date_source": "judgment", "review_flags": []}
SEGS = [{"kind": "order", "display_text": None}, {"kind": "held", "display_text": "The appeal fails on limitation."}]


def test_complete_sentence():
    assert complete_sentence("The appeal fails.")
    assert complete_sentence("“Section 96 applies.”")
    assert not complete_sentence("only because of the subject matter it is no bar.")
    assert not complete_sentence("Though the power under Section 561A i.e.")
    assert not complete_sentence("The appeal fails …")
    assert not complete_sentence("The appeal fails on")


def test_all_checks_pass():
    assert failures(GOOD, SEGS, 1) == []


def test_not_stated_date_passes_but_half_set_date_fails():
    assert failures({**GOOD, "judgment_date": None, "date_source": None}, SEGS, 1) == []
    assert "date_inconsistent" in failures({**GOOD, "judgment_date": None}, SEGS, 1)


def test_each_failure_is_reported():
    assert "no_result" in failures(GOOD, SEGS[1:], 1)
    assert "no_act_reference" in failures(GOOD, SEGS, 0)
    assert "no_bench" in failures({**GOOD, "bench": []}, SEGS, 1)
    assert "excluded_topic" in failures({**GOOD, "full_text": "a rape case"}, SEGS, 1)
    assert "review_flags" in failures({**GOOD, "review_flags": ["date_before_case_year:x"]}, SEGS, 1)
    assert failures({**GOOD, "review_flags": ["auto:no_result"]}, SEGS, 1) == []  # own flags are recomputed
    assert "broken_bangla_quote" in failures(GOOD, [SEGS[0], {"kind": "held", "display_text": "‡gvKÏgv ¯^xKvi Kiv nq Ges Avcxj ‡di‡Z ‡`Iqv nj, ‡Kvb LiP bvB|"}], 1)


def test_no_held_segment_is_its_own_reason():
    assert failures(GOOD, SEGS[:1], 1) == ["no_held_text"]
