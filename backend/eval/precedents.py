"""Precedent search eval (DOCS/precedents_eval.md). Read-only against the precedents DB (prec_reader).

    uv run python -m eval.precedents --out eval/results/precedents_<date>.json

24 fact patterns (eval/precedent_patterns.jsonl, SAMPLE_DATA_NOT_REAL_LAW): 4 per pilot area, each
with the statutes a verified analysis would cite, plus 4 outside the pilot areas that must get 0
cards. "before" = the first step-6 ranking (vector+text RRF, similarity >= 0.8, no statute gate);
"after" = statute-overlap gate + area match + RRF + score cut. Relevance is AREA-LEVEL: a card is
relevant when the judgment's areas (assigned at structuring from its full text, independently of
the query) include the pattern's area. It is not a lawyer's issue-level judgment.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.precedents import search as ps
from app.precedents.db import create_precedents_engine
from app.rag.search.e5_small_onnx import E5SmallOnnx, E5SmallQueryEmbedder

PATTERNS = Path(__file__).with_name("precedent_patterns.jsonl")
OLD_MIN_SIMILARITY = 0.8


async def before(session, query, vector, model, version) -> list[dict]:
    dense = [(r.id, r.judgment_id, float(r.similarity)) for r in (await session.execute(
        ps._DENSE, {"v": ps.vector_literal(vector), "m": model, "ver": version, "k": 50})).all()]
    sparse = [(r.id, r.judgment_id) for r in (await session.execute(ps._SPARSE, {"q": query, "k": 50})).all()]
    ranked = sorted(((j, e) for j, e in ps.fuse(dense, sparse).items() if e["similarity"] >= OLD_MIN_SIMILARITY),
                    key=lambda item: item[1]["score"], reverse=True)[:3]
    rows = {r.id: r for r in (await session.execute(ps._JUDGMENTS, {"ids": [j for j, _ in ranked]})).all()}
    return [{"case_number": rows[j].case_number, "areas": list(rows[j].areas)} for j, _ in ranked if j in rows]


async def after(session, query, vector, model, version, statutes, score_cut, min_mentions) -> list[dict]:
    found, _ = await ps.search_precedents(session, query, vector, model, version, ps.cited_statutes(statutes),
                                          score_cut=score_cut, min_mentions=min_mentions)
    return [{"case_number": p.case_number, "areas": p.areas, "quote": p.quote[:160]}
            for p in await ps.verify_precedents(session, found)]


def score(results: dict, patterns: list[dict]) -> dict:
    relevant = shown = fp_out = in_area_empty = 0
    for p in patterns:
        cards = results[p["id"]]
        if p["area"] is None:
            fp_out += len(cards)
            continue
        shown += len(cards)
        relevant += sum(p["area"] in c["areas"] for c in cards)
        in_area_empty += not cards
    in_area = [p for p in patterns if p["area"]]
    return {"precision_at_3": round(relevant / shown, 3) if shown else None, "cards_in_area": shown,
            "relevant_cards": relevant, "in_area_patterns_with_0_cards": in_area_empty,
            "patterns_in_area": len(in_area), "out_of_area_false_positive_cards": fp_out}


async def run(score_cuts: list[float]) -> dict:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    url = os.environ["PRECEDENTS_DATABASE_URL"].replace("postgresql://", "postgresql+asyncpg://")
    engine = create_precedents_engine(url)
    embedder = E5SmallQueryEmbedder(E5SmallOnnx())
    patterns = [json.loads(line) for line in PATTERNS.read_text(encoding="utf-8").splitlines() if line.strip()]
    report: dict = {"patterns": len(patterns), "relevance": "area-level (see module docstring)"}
    try:
        async with async_sessionmaker(engine)() as session:
            vectors = {p["id"]: embedder.embed_query(p["facts"]) for p in patterns}
            old = {p["id"]: await before(session, p["facts"], vectors[p["id"]], embedder.model_name,
                                         embedder.embedding_version) for p in patterns}
            report["before"] = {"metrics": score(old, patterns), "results": old}
            for mentions in (1, 2, 3):
                for cut in score_cuts:
                    new = {p["id"]: await after(session, p["facts"], vectors[p["id"]], embedder.model_name,
                                                embedder.embedding_version, p["statutes"], cut, mentions)
                           for p in patterns}
                    report[f"after_mentions_{mentions}_cut_{cut}"] = {"metrics": score(new, patterns), "results": new}
    finally:
        await engine.dispose()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--score-cuts", type=float, nargs="+", default=[0.0, 0.6, 0.8])
    args = parser.parse_args()
    report = asyncio.run(run(args.score_cuts))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    for key, value in report.items():
        if isinstance(value, dict):
            print(key, value["metrics"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
