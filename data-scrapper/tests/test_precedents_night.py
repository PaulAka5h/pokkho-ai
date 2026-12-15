from scraper.precedents import night


def row(n, division="HCD", label="Civil Revision", parties="A -vs- B", desc="Absolute", uploaded="01-JAN-24"):
    return {"division": division, "pdf_url": f"https://x/{n}.pdf", "case_label": label, "parties": parties,
            "short_description": desc, "uploaded_on": uploaded}


NEED = {"family": 150, "land": 100}


def test_high_court_first_newest_first_and_named_before_hinted():
    rows = [row(1, "AD", "Civil Appeal", desc="dower and maintenance"), row(2, uploaded="01-JAN-20"),
            row(3, uploaded="01-JAN-25"), row(4, desc="suit for dower under the Muslim Family Laws Ordinance")]
    family = night.candidates_for("family", rows, set())
    urls = [r["pdf_url"] for r in family]
    assert urls.index("https://x/4.pdf") < urls.index("https://x/3.pdf") < urls.index("https://x/2.pdf")  # named, then newest
    assert urls.index("https://x/4.pdf") < urls.index("https://x/1.pdf") < urls.index("https://x/3.pdf")  # named: HCD, AD, then hinted


def test_child_sexual_and_procedural_rows_are_never_queued():
    rows = [row(1, desc="custody of the minor child"), row(2, desc="rape under Nari-o-Shishu Ain"),
            row(3, label="Civil Revision contempt"), row(4, parties="Child -vs- X"), row(5)]
    assert [r["pdf_url"] for r in night.candidates_for("family", rows, set())] == ["https://x/5.pdf"]


def test_done_rows_are_skipped_and_each_row_is_queued_once_for_the_neediest_area():
    rows = [row(i) for i in range(1, 7)]  # Civil Revision serves both family and land
    queue = night.build_queue(rows, {"https://x/1.pdf"}, NEED, {})
    assert sorted(r["pdf_url"] for r in queue) == [f"https://x/{i}.pdf" for i in range(2, 7)]
    assert len({r["pdf_url"] for r in queue}) == len(queue)
    assert {r["queued_for"] for r in queue} == {"family", "land"}


def test_a_met_area_and_an_area_over_its_download_cap_get_no_more_rows():
    rows = [row(i) for i in range(1, 5)]
    assert night.build_queue(rows, set(), {"family": 0, "land": 5}, {}) and \
        {r["queued_for"] for r in night.build_queue(rows, set(), {"family": 0, "land": 5}, {})} == {"land"}
    capped = {"land": night.MAX_DOWNLOADS_FACTOR * night.TARGETS["land"]}
    assert night.build_queue(rows, set(), {"land": 5}, capped) == []


def test_narcotics_rows_are_found_by_listing_text_and_the_new_area_exists():
    assert "narcotics_2018" in night.AREAS and night.TARGETS["narcotics_2018"] == 80
    rows = [row(1, label="Criminal Appeal(H)", desc="Section 19(1) of the Narcotics Control Act, 2018 yaba")]
    assert night.candidates_for("narcotics_2018", rows, set())
