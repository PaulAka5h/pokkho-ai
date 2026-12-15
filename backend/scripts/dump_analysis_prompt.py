"""Show what a case analysis would send to the model, without calling one.

    cd backend && PYTHONPATH=. uv run python scripts/dump_analysis_prompt.py --case-id <uuid> --user-id <lawyer uuid>

Runs the same steps as app.case_analysis.service.run_analysis up to the model call (confirmed facts,
retrieval with the configured embedder and reranker, relevance threshold, provision selection) and
prints counts, chunk ids, Act and section, scores and estimated tokens. Read-only. No fact or statute
text is printed unless --show-prompt is given (local use only: it prints the case facts).
Uses DATABASE_URL and EMBEDDING_PROVIDER from the environment, so the embedder must match the database.
"""

import argparse
import asyncio
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.case_analysis import service
from app.case_analysis.analyzer import SYSTEM_PROMPT, FactInput, build_user_prompt, prompt_stats, select_provisions
from app.config import Settings
from app.database import user_transaction
from app.facts import repository as facts_repo
from app.rag.search.providers import get_query_embedder, get_reranker


async def main(args: argparse.Namespace) -> None:
    settings = Settings()
    factory = async_sessionmaker(create_async_engine(str(settings.database_url)))
    embedder, reranker = get_query_embedder(), get_reranker()
    async with user_transaction(factory, args.user_id) as session:
        rows = await facts_repo.facts_for_analysis(session, args.case_id)
        facts = [FactInput(r["id"], r["statement"], r["category"], r["statement_type"], r["fact_status"]) for r in rows]
        ranked, warnings = await service._retrieve(session, facts, embedder, reranker, None, None, rewriter=None)
    thresholds = service.Thresholds(settings.analysis_similarity_threshold, settings.analysis_min_rerank_score)
    threshold = thresholds.min_rerank_score if reranker.name != "mock" else thresholds.min_similarity
    relevant = [e for e in ranked if e["score"] >= threshold]
    provisions = select_provisions(relevant, facts)
    user = build_user_prompt(facts, provisions)
    stats = prompt_stats(facts, provisions, SYSTEM_PROMPT, user)
    print(f"facts={stats['facts']} reranker={reranker.name} threshold={threshold:.3f} warnings={warnings}")
    print(f"candidates={len(ranked)} relevant={len(relevant)} sent={len(provisions)} "
          f"tokens_est system={stats['system_tokens_est']} user={stats['user_tokens_est']}")
    for entry in ranked[:10]:
        hit = entry["hit"]
        sent = "SENT" if hit.chunk_id in {p.chunk_id for p in provisions} else ("below threshold" if entry["score"] < threshold else "not selected")
        print(f"  {entry['score']:.3f} {hit.act_title} s.{hit.section_number} {hit.language} {hit.chunk_id} [{sent}]")
    if args.show_prompt:
        print("\n--- user prompt ---\n" + user)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case-id", type=UUID, required=True)
    parser.add_argument("--user-id", type=UUID, required=True, help="a lawyer with access to the case (row level security)")
    parser.add_argument("--show-prompt", action="store_true")
    asyncio.run(main(parser.parse_args()))
