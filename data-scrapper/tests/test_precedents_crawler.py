"""Precedents pilot crawler: listing parsing, selection rules and politeness (no network)."""

from datetime import datetime
from pathlib import Path

import pytest

from scraper.precedents import client as client_module
from scraper.precedents.client import DHAKA, PoliteClient, StopCrawl, in_night_window
from scraper.precedents.listing import last_start, listing_url, parse_rows
from scraper.precedents.select import areas_for, is_excluded

FIXTURES = Path(__file__).parent / "fixtures" / "precedents"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_parse_ad_listing_rows_and_pager():
    html = _fixture("ad_listing.html")
    rows = parse_rows(html, "AD")
    assert len(rows) == 3
    first = rows[0]
    assert first.case_label == "Civil Appeal 163/2007"
    assert first.pdf_url == "https://www.supremecourt.gov.bd/resources/documents/1997493_CA163OF2007.pdf"
    assert first.uploaded_on == "08-NOV-26"
    assert first.court == "COURT NO. 1"  # AD keeps the court inside an HTML comment
    assert first.parties.startswith("Rupali Bank Limited")
    assert "artificial juridical person" in first.short_description
    assert last_start(html) == 350


def test_parse_hcd_listing_uses_page_dropdown():
    html = _fixture("hcd_listing.html")
    rows = parse_rows(html, "HCD")
    assert [r.court for r in rows][:2] == ["Annex Building Court No. 29", "Main Building Court No. 7"]
    assert last_start(html) > 6000  # 139 pages in the dropdown, not just the "Next" link


def test_listing_url_is_judgments_not_orders():
    assert "div_id=1&type_id=5&start=100" in listing_url("AD", 100)
    assert "div_id=2&type_id=5" in listing_url("HCD", 0)


@pytest.mark.parametrize(
    ("label", "description", "expected"),
    [
        ("Criminal Appeal 12/2020", "conviction under section 138 of the Negotiable Instruments Act, 1881", "ni_act_138"),
        ("Criminal Petition 9/2021", "offence of criminal breach of trust under section 406", "cheating_breach_of_trust"),
        ("Criminal Miscellaneous 3/2022", "proceeding quashed under section 561A of the Code", "crpc_bail_quashing"),
        ("Family Appeal 1/2019", "decree for dower and maintenance by the Family Court", "family"),
        ("Civil Revision 77/2015", "suit for declaration of title and recovery of khas possession", "land"),
    ],
)
def test_area_rules(label, description, expected):
    assert expected in areas_for(label, "A vs B", description)


@pytest.mark.parametrize(
    "description",
    [
        "bail refused in a case under section 9(1) of the Nari-o-Shishu Nirjatan Daman Ain",
        "the victim girl was raped; bail",
        "custody of the minor and maintenance",
        "guardianship of the children; dower",
        "Children Act, 2013: bail of the accused",
    ],
)
def test_sexual_offence_and_child_cases_are_excluded(description):
    assert areas_for("Criminal Miscellaneous 1/2020", "State vs X", description) == []
    assert is_excluded(description)


def test_unrelated_and_procedural_rows_are_not_selected():
    assert areas_for("Writ Petition 4068/2025", "Holy Garments", "Absolute") == []
    assert areas_for("Contempt Petition 19/2015", "A vs B", "bail") == []


def test_night_window_is_dhaka_time():
    assert in_night_window(datetime(2026, 12, 14, 23, 0, tzinfo=DHAKA))
    assert in_night_window(datetime(2026, 12, 15, 5, 59, tzinfo=DHAKA))
    assert not in_night_window(datetime(2026, 12, 15, 6, 0, tzinfo=DHAKA))
    assert not in_night_window(datetime(2026, 12, 14, 14, 0, tzinfo=DHAKA))


def test_client_refuses_faster_than_five_seconds():
    with pytest.raises(ValueError):
        PoliteClient(min_delay=1.0)


class _Clock:
    def __init__(self):
        self.now = 0.0
        self.slept: list[float] = []

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds

    def __call__(self):
        return self.now


def test_client_stops_after_three_errors_in_a_row(monkeypatch):
    clock = _Clock()
    polite = PoliteClient(enforce_night=False, sleep=clock.sleep, clock=clock)

    def failing_get(*args, **kwargs):
        raise client_module.requests.ConnectionError("down")

    monkeypatch.setattr(polite.session, "get", failing_get)
    assert polite.get("https://example.invalid/a") is None
    assert polite.get("https://example.invalid/b") is None
    with pytest.raises(StopCrawl):
        polite.get("https://example.invalid/c")
    assert polite.requests_made == 3
    assert clock.slept[:1] == [client_module.ERROR_PAUSE]  # paused after the first failure


def test_client_spaces_requests_at_least_five_seconds(monkeypatch):
    clock = _Clock()
    polite = PoliteClient(enforce_night=False, sleep=clock.sleep, clock=clock)

    class Ok:
        status_code = 200
        headers: dict = {}

    times: list[tuple[float, float]] = []

    def ok_get(*args, **kwargs):
        started = clock.now
        clock.now += 8.0  # a slow download
        times.append((started, clock.now))
        return Ok()

    monkeypatch.setattr(polite.session, "get", ok_get)
    for _ in range(4):
        assert polite.get("https://example.invalid/") is not None
    # each request starts at least MIN_DELAY after the previous one FINISHED
    assert all(nxt[0] - prev[1] >= client_module.MIN_DELAY for prev, nxt in zip(times, times[1:]))


def test_client_stops_outside_night_window(monkeypatch):
    monkeypatch.setattr(client_module, "in_night_window", lambda now=None: False)
    with pytest.raises(StopCrawl):
        PoliteClient().get("https://example.invalid/")


def test_type_hints_only_for_likely_case_types_and_never_for_excluded_rows():
    from scraper.precedents.select import type_hint

    assert type_hint("Criminal Misc 3/2022", "A vs B", "Absolute") == "crpc_bail_quashing"
    assert type_hint("Civil Revision 77/2015", "A vs B", "Rule discharged") == "land"
    assert type_hint("Criminal Appeal(A) 4/2020", "A vs State", "") == "criminal_ad"
    assert type_hint("Writ Petition 1/2020", "A vs B", "Absolute") is None
    assert type_hint("Criminal Misc 3/2022", "A vs B", "Nari-o-Shishu case") is None
    assert type_hint("Civil Review Petition 2/2020", "A vs B", "") is None
