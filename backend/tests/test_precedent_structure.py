"""Precedents pilot: rule-based structuring of public judgments (no network, no database).

Judgment-like text below is synthetic: SAMPLE_DATA_NOT_REAL_LAW.
"""

from datetime import date

import pymupdf

from app.precedents.extract import header, paragraphs, parse_date
from app.precedents.redact import display_parties, initials, redact_quote
from app.precedents.refs import citations, statute_refs
from app.precedents.segments import garbled, segment
from app.precedents.structure import structure_one

HEAD = [
    "IN THE SUPREME COURT OF BANGLADESH APPELLATE DIVISION",
    "Present: Mr. Justice Abul Kalam Sample, Chief Justice Mr. Justice Rahim Uddin Testcase",
    "CRIMINAL APPEAL NO. 12 OF 2020",
    "Karim Sample -Versus- The State",
    "Judgment on: The 6th August, 2021",
    "JUDGMENT",
]
BODY = [
    "1. The brief facts of the case are that the complainant issued a cheque which was dishonoured. SAMPLE_DATA_NOT_REAL_LAW.",
    "2. Mr. A. Lawyer, the learned Advocate for the appellant, submits that it is well settled that notice must be served.",
    "3. Having heard the learned Advocates and perused the record, the only question is whether notice was served.",
    "4. It is well settled that a demand notice under section 138 of the Negotiable Instruments Act, 1881 must be served "
    "within thirty days, as held in 33 DLR (AD) 13 and 2008 BLD (AD) 39. SAMPLE_DATA_NOT_REAL_LAW.",
    "5. In our view the complainant proved service of notice, so the conviction stands.",
    "6. In the result, the appeal is dismissed.",
    "Communicate this judgment at once.",
]


def test_parse_date_forms():
    assert parse_date("06.08.2021") == date(2021, 8, 6)
    assert parse_date("6th August, 2021") == date(2021, 8, 6)
    assert parse_date("31.02.2021") is None


def test_header_bench_date_case_number():
    head = header(HEAD + BODY)
    assert head.bench == ["Abul Kalam Sample", "Rahim Uddin Testcase"]
    assert head.judgment_date == date(2021, 8, 6) and head.date_source == "judgment"
    assert head.case_number == "CRIMINAL APPEAL No. 12 of 2020"
    assert HEAD[head.body_start - 1] == "JUDGMENT"


def test_citations_are_strings_only_and_statutes_link_to_acts():
    text = " ".join(BODY)
    assert citations(text) == ["33 DLR (AD) 13", "2008 BLD (AD) 39"]
    refs = statute_refs(text + " bail under section 561A Cr.P.C. and article 102 of the Constitution")
    found = {(r.act, r.section) for r in refs}
    assert ("Negotiable Instruments Act", "138") in found
    assert ("Code of Criminal Procedure", "561A") in found
    assert ("Constitution of the People's Republic of Bangladesh", "102") in found


def test_segments_rules_and_counsel_submissions_are_not_ratio():
    paras = HEAD + BODY
    text, segments, missing = segment(paras, header(paras).body_start)
    kinds = {s.kind: text[s.start: s.end] for s in segments}
    assert missing == []
    assert kinds["facts"].startswith("1. The brief facts")
    assert kinds["issues"].startswith("3. Having heard")
    assert kinds["ratio"].startswith("4. It is well settled")  # para 2 is counsel, not the court
    assert kinds["held"].startswith("5. In our view")
    assert kinds["order"] == "6. In the result, the appeal is dismissed."  # boilerplate left out


def test_held_comes_from_the_listing_short_description_as_exact_span():
    paras = HEAD + BODY
    listing = "In our view the complainant  proved service of notice, so the conviction stands."
    text, segments, _ = segment(paras, header(paras).body_start, listing)
    held = [s for s in segments if s.kind == "held"]
    assert [s.method for s in held] == ["listing_match"]
    assert text[held[0].start: held[0].end] == "In our view the complainant proved service of notice, so the conviction stands."


def test_missing_order_flags_llm():
    paras = HEAD + BODY[:5]
    _, _, missing = segment(paras, header(paras).body_start)
    assert "order" in missing


def test_garbled_legacy_bangla_is_detected():
    assert garbled("ক) িনɎ তপশীল বিনŪত সɑিȑ বাবদ বগুড়া যুǟ ĺজলা জজ ১ম আদালেতর ১/২ নং িববাদীর বাদীেʲ")
    assert not garbled("আদালত আপিল মঞ্জুর করিলেন।")


def test_family_parties_initials_and_victim_names_withheld():
    assert initials("Mst. Rina Akter") == "R.A."
    assert display_parties("Mst. Rina Akter -Versus- Md. Karim Uddin and others", family=True) == "R.A. v. K.U."
    text, changed = redact_quote("the victim Rina Akter was 12 years old", [])
    assert changed and "Rina" not in text and "[name withheld]" in text
    text, _ = redact_quote("Rina Akter claimed her dower from Karim Uddin", ["Mst. Rina Akter", "Md. Karim Uddin"])
    assert text == "R.A. claimed her dower from K.U."


def _pdf(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=1008)
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    return doc.tobytes()


def test_paragraphs_merge_wrapped_lines():
    pdf = _pdf([
        "1. The brief facts of the case are that the complainant issued a cheque which",
        "was dishonoured for insufficient funds.",
        "2. Having heard the learned Advocates we find no merit in the appeal.",
    ])
    paras = paragraphs(pdf)
    assert paras[0] == "1. The brief facts of the case are that the complainant issued a cheque which was dishonoured for insufficient funds."
    assert paras[1].startswith("2. Having heard")


def test_sexual_offence_case_is_excluded_entirely():
    pdf = _pdf(["The accused was convicted under section 9(1) of the Nari-o-Shishu Nirjatan Daman Ain, 2000."])
    row = {"pdf_url": "https://example.invalid/x.pdf", "division": "HCD", "case_label": "Criminal Appeal 1/2020",
           "parties": "X vs The State", "short_description": ""}
    result = structure_one(pdf, row, {"sha256": "abc"})
    assert result["status"] == "excluded"
    assert "text" not in result and "segments" not in result


def test_ad_style_disposal_signatures_and_signed_date():
    paras = HEAD[:4] + ["Date of Judgment. : The 11th May, 2023."] + BODY[:5] + [
        "Thus, the appeal is dismissed.",
        "C.J. J. J.",
        "The 16th August, 2022. /words-1178 /",
    ]
    head = header(paras)
    assert head.judgment_date == date(2023, 5, 11)
    text, segments, missing = segment(paras, head.body_start)
    assert "order" not in missing
    order = next(s for s in segments if s.kind == "order")
    assert text[order.start: order.end] == "Thus, the appeal is dismissed."


def test_signed_date_after_signatures_when_header_has_none():
    paras = HEAD[:4] + BODY[:5] + ["Thus, the appeal is allowed.", "J. J. The 1st February, 2022 halim/words-1842/-"]
    head = header(paras)
    assert head.judgment_date == date(2022, 2, 1) and head.date_source == "signed"


def test_procedural_listing_text_is_not_held_and_quoted_cases_are_not_ratio():
    paras = HEAD + BODY[:3] + [
        "“It is well settled that the complainant must prove service.” SAMPLE_DATA_NOT_REAL_LAW",
        "From the judgment and order dated 31.08.2016 passed by the High Court Division in Criminal Appeal No. 1 of 2016.",
    ] + BODY[4:6]
    listing = "From the judgment and order dated 31.08.2016 passed by the High Court Division in Criminal Appeal No. 1 of 2016.\nAppeal Nos. 63-66 of 2017 are directed against the common judgment of the High Court Division."
    text, segments, _ = segment(paras, header(paras).body_start, listing)
    assert all(s.method != "listing_match" for s in segments)
    assert not any(s.kind == "ratio" and text[s.start] == "“" for s in segments)


def test_order_starts_at_the_disposal_sentence():
    paras = HEAD + BODY[:5] + ["Nowhere did the complainant prove the agreement. The appeals are allowed."]
    text, segments, _ = segment(paras, header(paras).body_start)
    order = next(s for s in segments if s.kind == "order")
    assert text[order.start: order.end] == "The appeals are allowed."


def test_hard_wrapped_listing_summary_is_rejoined_into_whole_sentences():
    paras = HEAD + BODY[:4] + [
        "5. In our view the complainant proved service of notice, so the conviction stands. "
        "The High Court Division rightly refused to interfere with the conviction."
    ] + BODY[5:]
    listing = ("In our view the complainant proved service of notice, so the\nconviction stands. The High Court "
               "Division rightly refused to\ninterfere with the conviction.")
    text, segments, _ = segment(paras, header(paras).body_start, listing)
    held = [text[s.start: s.end] for s in segments if s.kind == "held"]
    assert held == ["In our view the complainant proved service of notice, so the conviction stands. "
                    "The High Court Division rightly refused to interfere with the conviction."]


def test_garbled_sutonny_latin1_and_lost_glyph_bangla_are_detected():
    assert garbled("Avjøvni bv‡g ‡gvKÏgv `v‡qi Kiv nq| ‡h‡nZz Avmvgx ‡`vlx mve¨¯Í ©")
    assert garbled('Section 9 and 10 of the said Ain are as follows: ""৯৷ (১) এ , , , , , , , , , , , , গ , 14[ গ ই , এ গ , গ , ই ]৷')
    assert not garbled("The cheque was dishonoured, and notice was served on 01.01.2020, within time.")


# --- fixes from the spot-check of 2026-12-15 (SAMPLE_DATA_NOT_REAL_LAW text) ---
from app.precedents.sentences import split_sentences  # noqa: E402
from app.precedents.structure import _AREA_RULES, _trim  # noqa: E402


def test_sentences_do_not_split_on_legal_abbreviations():
    text = ("Though the power under Section 561A i.e. the inherent power is wide, it is limited. "
            "See e.g. s. 426 and ss. 497, 498 of the Code; art. 102 applies, viz. the writ power. "
            "Mr. A.K.M. Rahman, J. agreed. The petition u/s. 561A is dismissed.")
    assert split_sentences(text) == [
        "Though the power under Section 561A i.e. the inherent power is wide, it is limited.",
        "See e.g. s. 426 and ss. 497, 498 of the Code; art. 102 applies, viz. the writ power.",
        "Mr. A.K.M. Rahman, J. agreed.",
        "The petition u/s. 561A is dismissed.",
    ]


def test_trim_never_cuts_at_an_abbreviation():
    quote = "Section 561A i.e. the inherent power does not empower bail to a convict. " + "x " * 400
    assert _trim(quote).startswith("Section 561A i.e. the inherent power does not empower bail to a convict.")
    assert not _trim(quote).endswith("i.e.")


def _labels(text):
    return {(r.act, r.label) for r in statute_refs(text)}


def test_subsections_are_kept_with_their_section():
    found = _labels("bail under section 426(2A) of the Code of Criminal Procedure was refused")
    assert found == {("Code of Criminal Procedure", "s.426(2A)")}


def test_subsection_digits_are_not_separate_sections():
    found = _labels("exclusive jurisdiction under section 4(1) of the Criminal Law Amendment Act, 1958 and the Penal Code")
    assert ("Penal Code", "s.1") not in found and ("Penal Code", "s.4") not in found


def test_bare_numbers_without_a_marker_are_ignored():
    found = _labels("Rules 1, 2, 26 and 27 apply; the Penal Code was amended in 2007. Section 109 of the Penal Code applies.")
    assert found == {("Penal Code", "s.109")}


def test_constitution_uses_articles():
    found = _labels("a petition under Article 102 of the Constitution and articles 27, 31 of the Constitution")
    assert found == {("Constitution of the People's Republic of Bangladesh", f"art.{n}") for n in ("102", "27", "31")}
    assert _labels("section 102 of the Constitution") == set()


def _land(text, refs=()):
    return _AREA_RULES["land"]([{"act": a, "section": s} for a, s in refs], text)


def test_land_needs_a_land_specific_signal():
    contract = "The agreement for sale of the Mill was not performed; part performance under the Transfer of Property Act."
    assert not _land(contract, [("Transfer of Property Act", "53A")])
    assert not _land("a writ petition about land allotted to the factory")
    assert not _land("a civil suit being Title Suit No. 33 of 2009 is pending")  # generic name of civil suits
    assert not _land("one passing mention", [("State Acquisition and Tenancy Act", "20")])
    assert _land("suit for declaration of title; entries in the S.A. khatian and R.S. khatian")
    assert _land("pre-emption under section 96", [("State Acquisition and Tenancy Act", "96"), ("State Acquisition and Tenancy Act", "96")])
    assert _land("a suit for recovery of khas possession", [("Specific Relief Act", "9")])
    assert not _land("no land words", [("Specific Relief Act", "9")])
    assert not _land("pre-emption", [("Specific Relief Act", "56")])


def test_date_from_an_earlier_proceeding_is_never_the_judgment_date():
    paras = [
        "IN THE SUPREME COURT OF BANGLADESH APPELLATE DIVISION",
        "Present: Mr. Justice Abul Kalam Sample",
        "CRIMINAL PETITION FOR LEAVE TO APPEAL NO. 516 OF 2017",
        "(From the judgment and order dated 07.04.2008 passed by the High Court Division)",
        "Date of hearing: 10.01.2018",
        "JUDGMENT",
        "The facts are SAMPLE_DATA_NOT_REAL_LAW.",
        "Accordingly, the petition is dismissed.",
        "J. The 15th January, 2018",
    ]
    head = header(paras)
    assert head.judgment_date == date(2018, 1, 15) and head.date_source == "signed"


def test_date_earlier_than_case_year_is_flagged_not_saved():
    paras = [
        "APPELLATE DIVISION",
        "CRIMINAL PETITION FOR LEAVE TO APPEAL NO. 516 OF 2017",
        "Date of Judgment: 07.04.2008",
        "JUDGMENT",
        "SAMPLE_DATA_NOT_REAL_LAW.",
    ]
    head = header(paras)
    assert head.judgment_date is None and head.date_source is None
    assert head.date_flag == "date_before_case_year:2008-04-07<2017"


def test_signed_date_without_space_after_comma_and_case_numbers_joined_by_with():
    paras = [
        "APPELLATE DIVISION",
        "CIVIL PETITION FOR LEAVE TO APPEAL NOS.94 WITH 397 OF 2010.",
        "(From the judgment and order dated 06.12.2009 passed in Civil Revision No.3492 of 2006)",
        "JUDGMENT",
        "SAMPLE_DATA_NOT_REAL_LAW. Accordingly, both the petitions are disposed of.",
        "CJ. J. J. The 16th April,2012.",
    ]
    head = header(paras)
    assert head.case_number == "CIVIL PETITION FOR LEAVE TO APPEAL No. 94 WITH 397 of 2010"
    assert head.judgment_date == date(2012, 4, 16) and head.date_source == "signed"


def test_reference_attaches_to_the_first_law_named_not_a_later_one():
    found = _labels("under section 26(2) of the Emergency Power Rules, 2007 read with section 109 of the Penal Code")
    assert found == {("Penal Code", "s.109")}


def test_reference_does_not_borrow_the_act_of_the_next_reference():
    found = _labels("an application under section 561A by the petitioner that a charge sheet under section 109 of the Penal Code was filed")
    assert found == {("Penal Code", "s.109")}


from app.precedents.sentences import expand_to_sentences  # noqa: E402


def test_quote_expands_to_whole_sentences_of_the_paragraph():
    text = "Intro para.\n\nThe suit was filed in 1990. It is well settled that pre-emption lies under section 96. The appeal fails."
    start = text.index("well settled")
    span = expand_to_sentences(text, start, start + 20)
    assert text[span[0]:span[1]] == "It is well settled that pre-emption lies under section 96."


def test_quote_runs_to_the_paragraph_end_and_skips_abbreviations():
    text = "SAMPLE_DATA_NOT_REAL_LAW.\n\nThe power under Section 561A i.e. the inherent power is wide."
    start = text.index("Section")
    span = expand_to_sentences(text, start, start + 15)
    assert text[span[0]:span[1]] == "The power under Section 561A i.e. the inherent power is wide."


def test_no_complete_sentence_means_no_quote():
    text = "SAMPLE_DATA_NOT_REAL_LAW.\n\nthe learned Judge held that the deed was"
    assert expand_to_sentences(text, text.index("held"), len(text)) is None


def test_act_named_before_the_section():
    assert _labels("pre-emption under the SAT Act s.96 was sought") == {("State Acquisition and Tenancy Act", "s.96")}
    assert _labels("the State Acquisition and Tenancy Act, 1950, section 96 applies") >= {("State Acquisition and Tenancy Act", "s.96")}


def test_act_cited_without_a_section_is_an_act_level_reference():
    assert _labels("the land vested under the State Acquisition and Tenancy Act") == {("State Acquisition and Tenancy Act", "(Act cited)")}


def test_order_rule_and_chapter_and_limitation_article():
    found = _labels("an application under Order 39 Rules 1 of the Code of Civil Procedure; Article 120 of the Limitation Act, 1908 governs;"
                    " Chapter XIV of the State Acquisition and Tenancy Act")
    assert found == {("Code of Civil Procedure", "O.39 r.1"), ("Limitation Act", "art.120"), ("State Acquisition and Tenancy Act", "Ch.14")}


def test_bare_numbers_and_bare_markers_never_make_references():
    assert _labels("u/s 96 the petition was allowed on 12.3.2001 in case no. 45") == set()
    assert _labels("Order 39 was passed on the same day; 96 of 1990") == set()


def test_limitation_act_sections_and_articles_both_count():
    assert _labels("section 5 of the Limitation Act and article 181 of the Limitation Act") == {
        ("Limitation Act", "s.5"), ("Limitation Act", "art.181")}


def test_segment_ending_after_its_paragraph_break():
    text = "SAMPLE_DATA_NOT_REAL_LAW.\n\nThe suit is not maintainable.\n\nHaving considered all."
    start = text.index("suit")
    span = expand_to_sentences(text, start, text.index("Having"))
    assert text[span[0]:span[1]] == "The suit is not maintainable."


def test_page_marks_are_not_quoted_and_page_split_paragraphs_rejoin():
    text = "SAMPLE_DATA_NOT_REAL_LAW.\n\n=16= In this regard the lease was valid."
    span = expand_to_sentences(text, text.index("lease"), len(text))
    assert text[span[0]:span[1]] == "In this regard the lease was valid."
    text = "SAMPLE_DATA_NOT_REAL_LAW.\n\nAs the point was\n\nnot considered in that case, the appeal fails."
    span = expand_to_sentences(text, text.index("not considered"), len(text))
    assert text[span[0]:span[1]] == "As the point was\n\nnot considered in that case, the appeal fails."
