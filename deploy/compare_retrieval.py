"""What /research/search returns for a case's own facts, to compare with the analysis' retrieval.

    cd backend
    DEMO_LAWYER_PASSWORD='...' uv run python ../deploy/compare_retrieval.py \
        --api https://<service>.onrender.com --origin https://<app>.vercel.app \
        --email lawyer@example.com --case-id <uuid> [--find "বাংলাদেশ গ্যাস আইন, ২০১০"]

Logs in, reads the case's confirmed facts, and searches (the same endpoint and k=10 as the research box):
the whole-case query the analysis builds (app.case_analysis.service.case_query), then each fact.
Prints Act, section, language and cosine only; fact text is not printed. --find searches for an Act title
(repeatable) to show whether the corpus has it. Compare with the Render log lines analysis.query,
analysis.retrieval and analysis.prompt of the same case. Read-only except the audit event each search writes.
"""

import argparse
import os
import sys

import httpx

GATE = 0.82  # DEFAULT_MIN_SIMILARITY["e5_small_onnx"], the analysis relevance gate


def show(label: str, hits: list[dict], top: int) -> None:
    print(f"\n== {label}")
    for hit in hits[:top]:
        similarity = hit.get("dense_similarity")
        mark = "" if similarity is None else (" >= gate" if similarity >= GATE else " < gate")
        print(f"  {similarity if similarity is not None else '  -  '} {hit['act_title'][:48]} "
              f"s.{hit['section_number']} [{hit['language']}]{mark}")
    if not hits:
        print("  (no results)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--email", default=os.getenv("DEMO_LAWYER_EMAIL", "demo.lawyer@example.com"))
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--find", action="append", default=[], help="an Act title to look for in the corpus")
    parser.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    password = os.environ.get("DEMO_LAWYER_PASSWORD")
    if not password:
        print("Set DEMO_LAWYER_PASSWORD in the environment", file=sys.stderr)
        return 2
    from app.case_analysis.analyzer import FactInput
    from app.case_analysis.service import case_query

    client = httpx.Client(base_url=args.api.rstrip("/"), timeout=args.timeout, headers={"Origin": args.origin.rstrip("/")})
    if client.post("/api/v1/auth/login", json={"email": args.email, "password": password}).status_code != 200:
        print("login failed", file=sys.stderr)
        return 1
    case = f"/api/v1/lawyer/cases/{args.case_id}"
    facts = client.get(f"{case}/facts/confirmed").json().get("facts", [])
    inputs = [FactInput(f["id"], f["statement"], f.get("category", ""), "", "") for f in facts]
    print(f"{len(facts)} confirmed fact(s)")

    def search(query: str) -> list[dict]:
        response = client.post(f"{case}/research/search", json={"query": query[:1000], "k": 10})
        return response.json().get("results", []) if response.status_code == 200 else []

    if inputs:
        show("whole-case query (as the analysis builds it)", search(case_query(inputs)), 10)
        for number, fact in enumerate(facts, start=1):
            show(f"fact {number}", search(fact["statement"]), 3)
    for title in args.find:
        found = [h for h in search(title) if title.lower() in h["act_title"].lower()]
        print(f"\n== corpus has '{title}': {'YES' if found else 'NOT FOUND'}" + (f" ({len(found)} hit(s) in top 10)" if found else ""))
    client.post("/api/v1/auth/logout")
    return 0


if __name__ == "__main__":
    sys.exit(main())
