"""Automated review of PENDING precedents (role prec_loader only).

    uv run python -m app.precedents.auto_review --reviewer "automated checks, approved by project owner (not lawyer-reviewed)"

A judgment is approved only if ALL checks pass; the approvals of one run form one review batch
(append-only audit record). A judgment that fails stays pending and its reasons are written to
review_flags as "auto:<reason>" (recomputed on every run; other flags are kept and count as a
failure). Approved judgments keep the status note "Precedent status not verified (may be
overruled) — check before relying". Never deletes, never logs judgment text.
"""

import argparse
import asyncio
import json
import re
import sys
from collections import Counter

import asyncpg

from app.precedents.load import _dsn
from app.precedents.segments import garbled
from app.precedents.sentences import _is_abbreviation
from app.precedents.structure import EXCLUDE

AREAS = {"ni_act_138", "cheating_breach_of_trust", "crpc_bail_quashing", "family", "land", "narcotics_2018"}
_STARTS = re.compile(r"^[\"“‘'(]?[A-Z0-9ঀ-৿]")
_ENDS = re.compile(r"[.?!।][\"”’')]?$")
NOTE = "Automated quality checks passed (area, exclusion, case no., bench, result, date, Act reference, complete held sentence, no broken Bangla). Not lawyer-reviewed."


def complete_sentence(text: str) -> bool:
    text = text.strip()
    if not (_STARTS.match(text) and _ENDS.search(text)) or text.endswith("…"):
        return False
    end = len(text.rstrip("\"”’')")) - 1
    return not _is_abbreviation(text, end)


def failures(j: dict, segments: list[dict], refs: int) -> list[str]:
    reasons = []
    if not j["areas"] or not set(j["areas"]) <= AREAS:
        reasons.append("area")
    if EXCLUDE.search(j["full_text"] or ""):
        reasons.append("excluded_topic")
    if not (j["case_number"] or "").strip():
        reasons.append("no_case_number")
    if not j["bench"]:
        reasons.append("no_bench")
    if not any(s["kind"] == "order" for s in segments):
        reasons.append("no_result")
    if j["judgment_date"] is None and j["date_source"] is not None:
        reasons.append("date_inconsistent")  # a missing date must be "not stated", never half-set
    if [f for f in j["review_flags"] if not f.startswith("auto:")]:
        reasons.append("review_flags")
    if refs == 0:
        reasons.append("no_act_reference")
    quotes = [s["display_text"] for s in segments if s["display_text"]]
    if not any(s["kind"] in {"held", "ratio"} for s in segments):
        reasons.append("no_held_text")
    elif not quotes or not all(complete_sentence(q) for q in quotes):
        reasons.append("held_not_complete_sentence")
    if any(garbled(q) for q in quotes):
        reasons.append("broken_bangla_quote")
    return reasons


async def review(reviewer: str) -> dict:
    conn = await asyncpg.connect(_dsn())
    stats: Counter[str] = Counter()
    try:
        judgments = await conn.fetch(
            """SELECT id, case_number, areas, bench, judgment_date, date_source, review_flags, full_text
               FROM public.judgments WHERE review_status = 'pending' ORDER BY imported_at"""
        )
        passed, failed = [], {}
        for j in judgments:
            segments = await conn.fetch(
                "SELECT kind, display_text FROM public.segments WHERE judgment_id = $1 AND superseded_at IS NULL", j["id"])
            refs = await conn.fetchval(
                "SELECT count(*) FROM public.statute_refs WHERE judgment_id = $1 AND superseded_at IS NULL", j["id"])
            reasons = failures(dict(j), [dict(s) for s in segments], refs)
            if reasons:
                failed[j["id"]] = (j, reasons)
            else:
                passed.append(j)
        async with conn.transaction():
            for judgment_id, (j, reasons) in failed.items():
                flags = [f for f in j["review_flags"] if not f.startswith("auto:")] + [f"auto:{r}" for r in reasons]
                await conn.execute("UPDATE public.judgments SET review_flags = $2, updated_at = now() WHERE id = $1",
                                   judgment_id, flags)
                stats.update(reasons)
            if passed:
                batch = await conn.fetchval(
                    """INSERT INTO public.review_batches (action, judgment_count, sample_checked, note, reviewer)
                       VALUES ('approve', $1, $1, $2, $3) RETURNING id""", len(passed), NOTE, reviewer)
                result = await conn.execute(
                    """UPDATE public.judgments SET review_status = 'approved', review_batch_id = $1,
                         review_flags = array(SELECT f FROM unnest(review_flags) f WHERE f NOT LIKE 'auto:%'),
                         updated_at = now() WHERE id = ANY($2) AND review_status = 'pending'""",
                    batch, [j["id"] for j in passed])
                assert result == f"UPDATE {len(passed)}", result
        return {"checked": len(judgments), "approved": len(passed), "still_pending": len(failed),
                "reasons": dict(stats)}
    finally:
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewer", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(asyncio.run(review(args.reviewer)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
