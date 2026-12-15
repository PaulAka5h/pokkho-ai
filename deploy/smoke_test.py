"""Smoke test for the Render demo (also drives the local memory measurement).

    cd backend
    DEMO_LAWYER_PASSWORD='...' uv run python ../deploy/smoke_test.py \
        --api https://<your-service>.onrender.com --origin https://<your-app>.vercel.app

Checks, in order: /health, /health/ready, login as the demo lawyer, the synthetic
case is listed, legal search returns approved statutes (EMBEDDING_PROVIDER), case
analysis runs on one confirmed fact (Gemini or the mock fallback), and a scanned
one-page PDF is uploaded (direct to B2 with intent/PUT/finalize when the backend has it, else
multipart), then polled every 3 s until its background OCR (Tesseract ben+eng) is ready.
With --precedents (PRECEDENTS_ENABLED=true on the backend): the analysis must cite NI Act s.138
(verified) and return >= 1 verified precedent card carrying the "not verified (may be overruled)"
label; then, logged in as the demo client (DEMO_CLIENT_EMAIL / DEMO_CLIENT_PASSWORD), no /client
GET route may contain precedent fields, case numbers or quotes. Everything it writes is
labelled SAMPLE_DATA_NOT_REAL_LAW. The password is read from the environment and
never printed. Exit code 0 only if every step passed.

--case-id <uuid> (DEMO_CASE_ID) or --case-title "<exact title>" (DEMO_CASE_TITLE) runs the checks on a
case you choose instead of the synthetic demo case (default: the case whose title starts with
SAMPLE_DATA_NOT_REAL_LAW). It must be listed for the logged-in lawyer. Because it is a real case, the
script writes nothing into it except the analysis run: it adds no synthetic fact and skips the OCR upload.
It needs confirmed facts of its own.

For a chosen case (or with --expect-act) the analysis must also have a verified finding:
--expect-act "<text in the Act title>" (DEMO_EXPECT_ACT) and --expect-section "<number>"
(DEMO_EXPECT_SECTION) name the one it must cite; without them any verified finding of any Act passes.

--precedents: when a cited section is in an area enabled for precedents (PRECEDENTS_AREAS, default land,
crpc_bail_quashing, ni_act_138, family) the analysis must return 1-3 verified, labelled cards; when the cited
Acts are outside those areas it must return none, and that passes (and says so). The default cheque case
still has to cite NI Act s.138.
"""

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path
import time

import httpx

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:  # `python ../deploy/smoke_test.py` puts deploy/, not the cwd, on sys.path
    sys.path.insert(0, str(BACKEND))

SAMPLE = "SAMPLE_DATA_NOT_REAL_LAW"
SEARCH_QUERY = "cheque dishonoured for insufficient funds, legal notice, prosecution"
FACT = (f"{SAMPLE}: The client's cheque of BDT 1,500,000 was returned unpaid for insufficient funds "
        "and no payment was made within 30 days of the legal notice.")


def step(name: str, ok: bool, detail: str = "") -> bool:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}", flush=True)
    return ok


def scanned_pdf() -> bytes:
    """An A4 page with no text layer (an image only), like a phone scan."""
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (2480, 3508), "white")  # A4 at 300 DPI
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 48)
    except OSError:
        font = ImageFont.load_default(size=48)
    lines = [SAMPLE, "LEGAL NOTICE", "Cheque No. 4928192 dated 10 January 2023",
             "returned unpaid for insufficient funds on 2 February 2023.",
             "Payment is demanded within thirty days of receipt."]
    for i, line in enumerate(lines):
        draw.text((200, 300 + i * 110), line, fill="black", font=font)
    jpeg = io.BytesIO()
    image.convert("L").save(jpeg, "JPEG", quality=70)  # grey JPEG, like a phone scan
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=jpeg.getvalue())
        return pdf.tobytes()


def start_upload(client: httpx.Client, case: str, data: bytes) -> tuple[str, dict]:
    """Upload the scan. Direct-to-storage (intent -> PUT -> finalize) when the backend has it, else multipart.

    Returns (how, document). A refused or failed upload returns ("error: ...", {}).
    """
    size = {"filename": "smoke-scan.pdf", "size_bytes": len(data), "content_type": "application/pdf",
            "title": f"{SAMPLE} smoke scan"}
    issued = client.post(f"{case}/documents/upload-intent", json=size)
    if issued.status_code in (404, 405):  # an older backend: the multipart endpoint does everything
        r = client.post(f"{case}/documents", files={"file": ("smoke-scan.pdf", data, "application/pdf")},
                        data={"title": f"{SAMPLE} smoke scan"})
        return "multipart", (r.json().get("document", {}) if r.status_code == 201 else {"_error": f"HTTP {r.status_code} {r.text[:150]}"})
    if issued.status_code != 201:
        return "direct", {"_error": f"intent HTTP {issued.status_code} {issued.text[:150]}"}
    intent = issued.json()
    # The presigned URL is for the bucket, not the API: no cookies, no Origin header of ours.
    stored = httpx.put(intent["upload_url"], content=data, headers=intent["headers"], timeout=120)
    if stored.status_code not in (200, 204):
        return "direct", {"_error": f"PUT to storage HTTP {stored.status_code}"}
    done = client.post(f"{case}/documents/{intent['document_id']}/finalize")
    if done.status_code != 200:
        return "direct", {"_error": f"finalize HTTP {done.status_code} {done.text[:150]}"}
    return "direct", done.json().get("document", {})


def wait_until_processed(client: httpx.Client, case: str, document: dict, timeout: float, interval: float = 3.0) -> dict:
    """Poll the document every `interval` seconds until it is ready/needs_review/failed or `timeout` passes."""
    deadline = time.monotonic() + timeout
    while True:
        if document.get("processing_status") in {"ready", "needs_review", "failed", "rejected"}:
            return document
        if time.monotonic() >= deadline:
            return {**document, "processing_status": "timeout"}
        time.sleep(interval)
        r = client.get(f"{case}/documents/{document['id']}")
        if r.status_code == 200:
            document = r.json()
            print(f"       ... {document.get('processing_status')} "
                  f"{document.get('pages_done')}/{document.get('pages_total')} pages", flush=True)


def ocr_check(client: httpx.Client, case: str, poll_timeout: float) -> bool:
    t = time.monotonic()
    how, doc = start_upload(client, case, scanned_pdf())
    if "_error" in doc or not doc.get("id"):
        return step("OCR upload to B2", False, f"{how}: {doc.get('_error', 'no document returned')}")
    doc = wait_until_processed(client, case, doc, poll_timeout)
    status = doc.get("processing_status")
    return step("OCR upload to B2", status in {"ready", "needs_review"},
                f"{how} upload, {status}, {doc.get('pages_done')}/{doc.get('pages_total')} pages, "
                f"{time.monotonic() - t:.1f}s" + (f" (gave up after {poll_timeout:.0f}s)" if status == "timeout" else "")
                + (f", error {doc.get('processing_error')}" if doc.get("processing_error") else "")
                + (f", detail: {doc.get('processing_error_detail')}" if doc.get("processing_error_detail") else ""))


BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
DEFAULT_PRECEDENT_AREAS = ["land", "crpc_bail_quashing", "ni_act_138", "family"]  # app.config.Settings default


def verified_citations(result: dict) -> list[tuple[str, str]]:
    """(Act title, section) of every finding whose citation passed the verifier."""
    return [((f["section_citation"].get("act_title") or ""), str(f["section_citation"].get("section") or ""))
            for f in result.get("findings") or [] if f["section_citation"].get("verified")]


def expected_citation_check(result: dict, act: str | None, section: str | None) -> bool:
    """>= 1 verified finding; if given, one whose Act title contains `act` and whose section is `section`."""
    cited = verified_citations(result)
    wanted = " ".join(p for p in (f"Act containing '{act}'" if act else "", f"s.{section}" if section else "") if p)
    matches = [(t, n) for t, n in cited if (not act or act.lower() in t.lower())
               and (not section or re.match(rf"{re.escape(section.translate(BN_DIGITS))}(?![0-9])",
                                            n.translate(BN_DIGITS).strip()))]
    shown = ", ".join(f"{t[:40]} s.{n}" for t, n in cited[:4]) or "none"
    return step("analysis has a verified finding" + (f" ({wanted})" if wanted else ""), bool(matches),
                f"{len(cited)} verified; cited: {shown}")


def enabled_precedent_areas() -> set[str]:
    """PRECEDENTS_AREAS as the backend reads it (a JSON list in the env), else the default four."""
    raw = os.getenv("PRECEDENTS_AREAS")
    return set(json.loads(raw)) if raw else set(DEFAULT_PRECEDENT_AREAS)


PRECEDENT_LABEL = "not verified (may be overruled)"
PRECEDENT_KEYS = ("precedents", "status_note", "quote_kind", "judgment_id")


def precedents_check(result: dict, require_s138: bool = True,
                     enabled: set[str] | None = None) -> tuple[bool, list[str]]:
    """Precedent cards for the cited sections. Returns (ok, needles).

    require_s138 (the default cheque case): the analysis must cite NI Act s.138 (verified).
    Cited sections in an enabled area: >= 1 verified card with the label, at most 3. Cited Acts outside
    the enabled areas: no card is the right answer and passes."""
    from app.precedents.search import areas_of, cited_statutes

    enabled = enabled_precedent_areas() if enabled is None else enabled
    cites_138 = any("negotiable" in t.lower() and n.startswith("138") for t, n in verified_citations(result))
    cards = result.get("precedents") or []
    good = [c for c in cards if c.get("verified") and PRECEDENT_LABEL in (c.get("status_note") or "")]
    ok = step("analysis cites NI Act s.138 (verified)", cites_138,
              f"{len(result.get('findings') or [])} finding(s)") if require_s138 else True
    in_scope = areas_of(cited_statutes(verified_citations(result))) & enabled
    if not in_scope:
        ok &= step("precedent cards", not cards,
                   f"cited Acts are outside the enabled areas ({', '.join(sorted(enabled))}): "
                   + ("0 cards, as expected" if not cards else f"{len(cards)} card(s) shown for a disabled area"))
        return ok, []
    ok &= step("precedent cards", bool(good) and len(good) == len(cards) and len(cards) <= 3,
               f"searched={result.get('precedents_searched')}, {len(cards)} card(s), {len(good)} verified+labelled"
               + "".join(f"\n         - {c.get('case_number')} ({c.get('division')}, {c.get('judgment_date')})" for c in cards))
    needles = [c["case_number"] for c in cards if c.get("case_number")] + [c["quote"][:60] for c in cards if c.get("quote")]
    return ok, needles


def client_leak_check(api: str, origin: str, timeout: float, needles: list[str]) -> bool:
    """Every /client GET route (case ids filled in) must be free of precedent fields and text."""
    import json
    from pathlib import Path

    email, password = os.environ.get("DEMO_CLIENT_EMAIL"), os.environ.get("DEMO_CLIENT_PASSWORD")
    if not (email and password):
        return step("client routes carry no precedents", False, "set DEMO_CLIENT_EMAIL and DEMO_CLIENT_PASSWORD")
    spec = json.loads((Path(__file__).resolve().parents[1] / "frontend" / "openapi.json").read_text(encoding="utf-8"))
    routes = [p for p, ops in spec["paths"].items() if p.startswith("/api/v1/client/") and "get" in ops]
    client = httpx.Client(base_url=api, timeout=timeout, headers={"Origin": origin})
    try:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        if not step("login as demo client", r.status_code == 200, f"HTTP {r.status_code}"):
            return False
        cases = client.get("/api/v1/client/cases").json()
        cases = cases.get("items", cases) if isinstance(cases, dict) else cases
        case_ids = [c["id"] for c in cases if isinstance(c, dict) and "id" in c]
        checked, leaks = 0, []
        for route in routes:
            params = route.count("{")
            if params == 0:
                urls = [route]
            elif params == 1 and "{case_id}" in route:
                urls = [route.replace("{case_id}", cid) for cid in case_ids]
            else:
                continue  # needs ids of documents/updates/lawyers: covered by the case routes that list them
            for url in urls:
                r = client.get(url)
                if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                    continue
                checked += 1
                body = r.text
                if any(f'"{key}"' in body for key in PRECEDENT_KEYS) or any(n and n in body for n in needles):
                    leaks.append(url)
        client.post("/api/v1/auth/logout")
    finally:
        client.close()
    return step("client routes carry no precedents", checked > 0 and not leaks,
                f"{checked} JSON response(s) over {len(case_ids)} case(s)" + (f", LEAK in {leaks}" if leaks else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="Backend base URL, e.g. https://x.onrender.com")
    parser.add_argument("--origin", required=True, help="APP_ORIGIN the backend expects (the Vercel URL)")
    parser.add_argument("--email", default=os.getenv("DEMO_LAWYER_EMAIL", "demo.lawyer@example.com"))
    parser.add_argument("--case-id", default=os.getenv("DEMO_CASE_ID"),
                        help="Run on this case id instead of the synthetic demo case (env DEMO_CASE_ID). "
                             "Adds no fact and uploads no scan; the case needs confirmed facts")
    parser.add_argument("--case-title", default=os.getenv("DEMO_CASE_TITLE"),
                        help="Run on the case with exactly this title (env DEMO_CASE_TITLE); same rules as --case-id")
    parser.add_argument("--expect-act", default=os.getenv("DEMO_EXPECT_ACT"),
                        help="Text the cited Act's title must contain (env DEMO_EXPECT_ACT); default: any verified finding")
    parser.add_argument("--expect-section", default=os.getenv("DEMO_EXPECT_SECTION"),
                        help="Section number the analysis must cite (env DEMO_EXPECT_SECTION)")
    parser.add_argument("--skip-analysis", action="store_true")
    parser.add_argument("--skip-ocr", action="store_true")
    parser.add_argument("--precedents", action="store_true",
                        help="Backend runs with PRECEDENTS_ENABLED=true: check precedent cards and the /client routes")
    parser.add_argument("--timeout", type=float, default=180, help="Seconds per request (Render cold start)")
    parser.add_argument("--poll-timeout", type=float, default=180,
                        help="Seconds to wait for the uploaded document to finish processing (polled every 3 s)")
    args = parser.parse_args()
    password = os.environ.get("DEMO_LAWYER_PASSWORD")
    if not password:
        print("Set DEMO_LAWYER_PASSWORD in the environment", file=sys.stderr)
        return 2

    api = args.api.rstrip("/")
    client = httpx.Client(base_url=api, timeout=args.timeout, headers={"Origin": args.origin.rstrip("/")})
    ok = True

    r = client.get("/health")
    ok &= step("GET /health", r.status_code == 200, f"HTTP {r.status_code}")
    r = client.get("/health/ready")
    ok &= step("GET /health/ready (Neon)", r.status_code == 200, f"HTTP {r.status_code}")
    if not ok:
        return 1

    r = client.post("/api/v1/auth/login", json={"email": args.email, "password": password})
    if not step("login as demo lawyer", r.status_code == 200, f"HTTP {r.status_code}"):
        return 1

    r = client.get("/api/v1/cases")
    body = r.json() if r.status_code == 200 else {}
    cases = body.get("items", body) if isinstance(body, dict) else body
    chosen = bool(args.case_id or args.case_title)
    if chosen:
        demo = next((c for c in cases if (not args.case_id or str(c.get("id")) == args.case_id)
                     and (not args.case_title or c.get("title") == args.case_title)), None)
        if not step("chosen case listed", demo is not None, f"{len(cases)} case(s)"):
            return 1
    else:
        demo = next((c for c in cases if str(c.get("title", "")).startswith(SAMPLE)), None)
        if not step("synthetic demo case listed", demo is not None, f"{len(cases)} case(s)"):
            return 1
    case = f"/api/v1/lawyer/cases/{demo['id']}"

    t = time.monotonic()
    r = client.post(f"{case}/research/search", json={"query": SEARCH_QUERY, "k": 5})
    found = r.json() if r.status_code == 200 else {}
    hits = found.get("results", [])
    mode = found.get("retrieval_mode")
    ok &= step("legal search", bool(hits) and mode == "hybrid",
               f"HTTP {r.status_code}, {len(hits)} hits in {time.monotonic() - t:.1f}s, "
               f"mode {mode}, embeddings {found.get('embedding_model')}"
               + (f", top: {hits[0].get('act_title')} s.{hits[0].get('section_number')} "
                  f"(cosine {hits[0].get('dense_similarity')})" if hits else "")
               + ("" if r.status_code == 200 else f", {r.text[:200]}"))

    if not args.skip_analysis:
        confirmed = client.get(f"{case}/facts/confirmed")
        has_facts = confirmed.status_code == 200 and bool(confirmed.json().get("facts"))
        if chosen and not step("chosen case has a confirmed fact", has_facts,
                               "confirm facts on this case first" if not has_facts else ""):
            return 1
        if confirmed.status_code == 200 and not has_facts and not chosen:
            r = client.post(f"{case}/facts", json={"category": "act_or_omission", "statement": FACT})
            step("enter one synthetic fact", r.status_code == 201, f"HTTP {r.status_code}")
        t = time.monotonic()
        r = client.post(f"{case}/analysis", json={})
        detail = f"HTTP {r.status_code} in {time.monotonic() - t:.1f}s"
        result = r.json() if r.status_code == 201 else {}
        if result:
            detail += (f", status {result.get('status')}, origin {result.get('origin')} ({result.get('provider')}), "
                       f"{len(result.get('findings') or [])} finding(s)")
        # The cheque-dishonour fact is squarely in the knowledge base: abstaining here
        # would mean the similarity threshold does not fit the embedding model.
        ok &= step("case analysis", result.get("status") == "succeeded", detail)
        if chosen or args.expect_act or args.expect_section:
            ok &= expected_citation_check(result, args.expect_act, args.expect_section)
        if args.precedents:
            cards_ok, needles = precedents_check(result, require_s138=not (chosen or args.expect_act or args.expect_section))
            ok &= cards_ok
            ok &= client_leak_check(api, args.origin.rstrip("/"), args.timeout, needles)

    if chosen and not args.skip_ocr:
        print("[SKIP] OCR upload: not writing a scan into a chosen case", flush=True)
    elif not args.skip_ocr:
        ok &= ocr_check(client, case, args.poll_timeout)

    client.post("/api/v1/auth/logout")
    print("ALL PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
