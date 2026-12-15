from app.precedents.night_report import tally
from app.precedents.refs import statute_refs
from app.precedents.structure import _AREA_RULES


def test_tally_counts_each_outcome_per_area_with_pending_reasons():
    state = {"run_downloads": {"a": "family", "b": "family", "c": "family", "d": "land", "e": "land"}}
    docs = {"a": {"status": "structured", "areas": ["family"]}, "b": {"status": "structured", "areas": ["family"]},
            "c": {"status": "out_of_scope"}, "d": {"status": "excluded"},
            "e": {"status": "structured", "areas": ["land"]}}
    db = {"a": {"review_status": "approved", "review_flags": []},
          "b": {"review_status": "pending", "review_flags": ["auto:no_date"]}}
    result = tally(state, docs, db)["areas"]
    assert result["family"] == {"downloaded": 3, "loaded": 2, "approved": 1, "pending": 1, "dropped": 1}
    assert result["land"] == {"downloaded": 2, "excluded": 1, "not_loaded": 1}
    assert tally(state, docs, db)["pending_reasons"] == {"family": {"auto:no_date": 1}}


def test_narcotics_area_needs_the_2018_act_and_is_not_triggered_by_other_acts():
    rule = _AREA_RULES["narcotics_2018"]
    yes = statute_refs("bail under section 19(1) of the Narcotics Control Act, 2018 is refused")
    no = statute_refs("section 420 of the Penal Code and section 138 of the Negotiable Instruments Act")
    assert rule([r.to_dict() for r in yes], "") and not rule([r.to_dict() for r in no], "")
