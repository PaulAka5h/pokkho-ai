"""Structure downloaded judgments into JSON (rules first; no network, no database).

    uv run python -m app.precedents.structure --raw ../data-scrapper/data/raw/precedents \
        --out ../data-scrapper/data/processed/precedents [--limit 50]

Reads candidates.jsonl (listing rows) and downloads.jsonl (sha256 -> PDF) written by the
crawler. Writes one <sha256>.json per judgment plus summary.json. Judgments whose rules fail
are flagged `needs_llm` (LLM segmenting runs later, batched and cached by sha256); sexual
offence and child cases are written as `excluded` with only the reason.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from app.precedents.extract import header, paragraphs
from app.precedents.redact import display_parties, redact_quote, split_parties
from app.precedents.refs import citations, statute_refs
from app.precedents.segments import segment
from app.precedents.sentences import expand_to_sentences, sentence_ends

EXCLUDE = re.compile(
    r"nari\s*-?\s*o\s*-?\s*shishu|women\s+and\s+children\s+repression|children\s+act|\brap(?:e|ed|ing)\b|"
    r"sexual\s+(?:assault|harassment|intercourse|offence)|pornograph|juvenile|শিশু|ধর্ষণ",
    re.I,
)
def _base(ref: dict) -> str:
    """"138(1)" -> "138": areas are decided on the section itself."""
    if ref.get("unit", "section") not in {"section", "article"}:
        return ""  # orders, chapters and Act-level citations never decide an area
    return re.match(r"\d{1,3}[A-Z]{0,2}", ref["section"]).group(0)


# Land needs a land-specific signal: a land suit, the SAT Act, survey/record-of-rights material, or a
# Specific Relief Act possession/declaration provision. A contract or writ dispute that merely
# involves property (e.g. only TPA s.53A) is not "land".
_LAND_SUIT = re.compile(
    r"\btitle\s+suit|\bpartition\s+suit|suit\s+for\s+partition|pre-?emption|\bpossession\s+suit|"
    r"suit\s+for\s+(?:recovery\s+of\s+)?(?:khas\s+)?possession|declaration\s+of\s+title|\bkhatian\b|"
    r"record\s+of\s+rights?|record-of-rights?|\b(?:C\.?\s?S\.?|S\.?\s?A\.?|R\.?\s?S\.?|B\.?\s?S\.?)\s+(?:khatian|record|plot|survey)",
    re.I,
)
_SRA_LAND = {"8", "9", "42"}
_AREA_RULES = {
    "ni_act_138": lambda refs, t: any(r["act"] == "Negotiable Instruments Act" and _base(r) in {"138", "138A", "140", "141"} for r in refs),
    "cheating_breach_of_trust": lambda refs, t: any(r["act"] == "Penal Code" and _base(r) in {"405", "406", "409", "415", "417", "420"} for r in refs),
    "crpc_bail_quashing": lambda refs, t: any(r["act"] == "Code of Criminal Procedure" and _base(r) in {"497", "498", "561A"} for r in refs),
    "family": lambda refs, t: any(r["act"] in {"Family Courts Ordinance", "Muslim Family Laws Ordinance"} for r in refs)
    or bool(re.search(r"\bdower\b|den\s*mohr|\bkhula\b|\btalaq\b", t, re.I)),
    "land": lambda refs, t: _is_land(refs, t),
    # Narcotics Control Act 2018 bail/trial (crawled, not enabled in the app: PRECEDENTS_AREAS).
    "narcotics_2018": lambda refs, t: any(r["act"] == "Narcotics Control Act" for r in refs),
}


def _is_land(refs: list[dict], text: str) -> bool:
    """Weight, not a single mention. "Title Suit No." is the generic name of most civil suits in
    Bangladesh, so it is not a land signal by itself; a criminal or contract case that merely
    mentions a related civil suit, or cites the SAT Act once, is not a land judgment."""
    strong = sum(1 for m in _LAND_SUIT.finditer(text) if not m.group(0).lower().startswith("title suit"))
    sat = sum(r.get("count", 1) for r in refs if r["act"] == "State Acquisition and Tenancy Act")
    sra = any(r["act"] == "Specific Relief Act" and _base(r) in _SRA_LAND for r in refs)
    return sat >= 2 or (sra and strong >= 1) or strong >= 3
QUOTE_CHARS = 700  # display_text is capped at 800 in the DB; redaction may lengthen a quote


def _trim(quote: str, limit: int = QUOTE_CHARS) -> str:
    """At most `limit` characters, cut at the last real sentence end (abbreviations do not count)."""
    if len(quote) <= limit:
        return quote
    ends = [e for e in sentence_ends(quote) if limit // 3 < e <= limit]
    return quote[: ends[-1]] if ends else quote[:limit].rsplit(" ", 1)[0] + " …"


def _language(text: str) -> str:
    bangla = sum(1 for ch in text if "ঀ" <= ch <= "৿")
    letters = sum(1 for ch in text if ch.isalpha()) or 1
    return "bn" if bangla / letters > 0.3 else "en"


def structure_one(pdf_bytes: bytes, row: dict, download: dict) -> dict:
    paras = paragraphs(pdf_bytes)
    full = "\n\n".join(paras)
    base = {"sha256": download["sha256"], "source_url": row["pdf_url"], "division": row["division"]}
    excluded = EXCLUDE.search(full)
    if excluded:
        return {**base, "status": "excluded", "reason": "sexual_offence_or_child_case"}
    head = header(paras)
    text, segments, missing = segment(paras, head.body_start, row.get("short_description", ""))
    refs = [r.to_dict() for r in statute_refs(text)]
    areas = [area for area, rule in _AREA_RULES.items() if rule(refs, text)]
    family = "family" in areas
    party_names = split_parties(row["parties"]) if family else []
    quotes = []
    for seg in segments:
        if seg.kind not in {"held", "ratio"}:
            continue
        # Quote whole sentences of the judgment itself; a span with no complete sentence is not quoted.
        span = expand_to_sentences(text, seg.start, seg.end)
        if span is None:
            continue
        quote, redacted = redact_quote(_trim(re.sub(r"\s+", " ", text[span[0]: span[1]])), party_names)
        if quote.endswith("…"):
            continue  # a single sentence longer than the quote limit: not quoted
        quotes.append({"kind": seg.kind, "start": seg.start, "end": seg.end, "display": quote, "redacted": redacted})
    return {
        **base,
        "status": "structured" if areas else "out_of_scope",
        "areas": areas,
        "listing_areas": row.get("areas", []),
        "court": "Supreme Court of Bangladesh",
        "division_name": "Appellate Division" if row["division"] == "AD" else "High Court Division",
        "bench": head.bench,
        "judgment_date": head.judgment_date.isoformat() if head.judgment_date else None,
        "date_source": head.date_source,
        "date_flag": head.date_flag,
        "case_number": head.case_number or row["case_label"],
        "listing_case_label": row["case_label"],
        "parties_published": row["parties"],
        "parties_display": display_parties(row["parties"], family),
        "language": _language(text),
        "citations": citations(text),
        "statutes": refs,
        "segments": [s.to_dict(text) for s in segments],
        "display_quotes": quotes,
        "needs_llm": bool(missing),
        "missing": missing,
        "text_chars": len(text),
        "paragraphs": len(paras),
        "text": text,
    }


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--skip-existing", action="store_true", help="leave judgments that already have an output file")
    args = parser.parse_args(argv)
    # Listing rows: the full manifest, overridden by candidates (which carry the listing areas/tier).
    rows = {r["pdf_url"]: r for r in _read_jsonl(args.raw / "manifest.jsonl")}
    rows.update({r["pdf_url"]: r for r in _read_jsonl(args.raw / "candidates.jsonl")})
    downloads = _read_jsonl(args.raw / "downloads.jsonl")[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    statuses: Counter[str] = Counter()
    for download in downloads:
        row = rows.get(download["pdf_url"])
        if row is None or (args.skip_existing and (args.out / f"{download['sha256']}.json").exists()):
            continue
        result = structure_one((args.raw / "pdf" / download["file"]).read_bytes(), row, download)
        (args.out / f"{download['sha256']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        statuses[result["status"]] += 1
        print(f"{result['status']:<13} {row['division']:<3} {row['case_label'][:40]:<40} areas={result.get('areas')} missing={result.get('missing')}")
    print(dict(statuses))
    return 0


if __name__ == "__main__":
    sys.exit(main())
