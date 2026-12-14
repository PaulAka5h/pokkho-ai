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
