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

EXCLUDE = re.compile(
    r"nari\s*-?\s*o\s*-?\s*shishu|women\s+and\s+children\s+repression|children\s+act|\brap(?:e|ed|ing)\b|"
    r"sexual\s+(?:assault|harassment|intercourse|offence)|pornograph|juvenile|শিশু|ধর্ষণ",
    re.I,
)
_LAND_WORDS = re.compile(r"\bpartition\s+suit|pre-?emption|declaration\s+of\s+title|\bkhatian\b|record\s+of\s+rights", re.I)
_LAND_CONTEXT = re.compile(r"\bmouza\b|\bdag\b|\bkhatian\b|title\s+suit|\bland\b.{0,40}\bpossession", re.I)
_AREA_RULES = {
    "ni_act_138": lambda refs, t: any(r["act"] == "Negotiable Instruments Act" and r["section"] in {"138", "138A", "140", "141"} for r in refs),
    "cheating_breach_of_trust": lambda refs, t: any(r["act"] == "Penal Code" and r["section"] in {"405", "406", "409", "415", "417", "420"} for r in refs),
    "crpc_bail_quashing": lambda refs, t: any(r["act"] == "Code of Criminal Procedure" and r["section"] in {"497", "498", "561A"} for r in refs),
    "family": lambda refs, t: any(r["act"] in {"Family Courts Ordinance", "Muslim Family Laws Ordinance"} for r in refs)
    or bool(re.search(r"\bdower\b|den\s*mohr|\bkhula\b|\btalaq\b", t, re.I)),
    "land": lambda refs, t: any(r["act"] in {"State Acquisition and Tenancy Act", "Specific Relief Act"} for r in refs)
    or bool(_LAND_WORDS.search(t))
    # the Transfer of Property Act alone is often a mortgage/banking case: count it only with land words
    or (any(r["act"] == "Transfer of Property Act" for r in refs) and bool(_LAND_CONTEXT.search(t))),
}
QUOTE_CHARS = 600


def _trim(quote: str, limit: int = QUOTE_CHARS) -> str:
    """At most `limit` characters, cut at the last sentence end (never mid-sentence when avoidable)."""
    if len(quote) <= limit:
        return quote
    cut = max(quote.rfind(". ", 0, limit), quote.rfind("। ", 0, limit))
    return quote[: cut + 1] if cut > limit // 3 else quote[:limit].rsplit(" ", 1)[0] + " …"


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
        quote, redacted = redact_quote(_trim(text[seg.start: seg.end]), party_names)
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
    args = parser.parse_args(argv)
    rows = {r["pdf_url"]: r for r in _read_jsonl(args.raw / "candidates.jsonl")}
    downloads = _read_jsonl(args.raw / "downloads.jsonl")[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    statuses: Counter[str] = Counter()
    for download in downloads:
        row = rows.get(download["pdf_url"])
        if row is None:
            continue
        result = structure_one((args.raw / "pdf" / download["file"]).read_bytes(), row, download)
        (args.out / f"{download['sha256']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        statuses[result["status"]] += 1
        print(f"{result['status']:<13} {row['division']:<3} {row['case_label'][:40]:<40} areas={result.get('areas')} missing={result.get('missing')}")
    print(dict(statuses))
    return 0


if __name__ == "__main__":
    sys.exit(main())
