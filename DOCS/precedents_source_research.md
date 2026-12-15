# Precedents pilot: source research (step 1)

Branch `feat/precedents-pilot`, 2026-12-14. Research only: no scraper, no migration and no data yet.
Everything below was checked on the live sites with a handful of slow, single requests (listing pages, three
sample PDFs, robots.txt, the Copyright Act text on bdlaws).

## 1. Sources found

| Source | What it holds | Volume (checked 2026-12-14) | Format | Use in pilot |
| --- | --- | --- | --- | --- |
| supremecourt.gov.bd "Judgments", High Court Division (`?page=judgments.php&div_id=2&type_id=5`) | Full judgments uploaded by the court | ~139 listing pages x 50 = **~6,900**, uploaded 2011 to today (newest 14-Dec-2026) | Born-digital PDF (MS Word export), text layer present; samples: 9 to 25 pages, 15 to 29k characters, mostly English, some Bangla | **Yes: main source** |
| same, Appellate Division (`div_id=1&type_id=5`) | Full AD judgments | ~8 pages x 50 = **~360-400** | Same | **Yes** |
| same, "Orders" (`type_id=4`) | Orders, interim and advance orders (HCD ~3,200; AD 10) | | PDF | No (not reasoned precedents) |
| SCOB: Supreme Court Online Bulletin (`resources/bulletin/N_SCOB_YYYY.pdf`) | The court's own official law report: selected AD and HCD judgments with headnotes; citation form "19 SCOB [2024] AD 1" | 20 volumes, 1 SCOB 2015 to 20 SCOB 2025, 4.5 to 10 MB each | PDF | Yes, for **official SCOB citations** (match by case number); not as a second text copy |
| "অনুবাদ (Google)" links next to each judgment | Machine translations via Google | | | **No**: machine translation, not an authoritative text |
| decision.bdcourts.gov.bd | Subordinate (district) court judgments and orders | | Login and search portal | **No**: not binding precedent |
| DLR, BLD, MLR, BLC, ALR, BLT, LNJ, CLR | Commercial law reports | | | **Never ingested**; their citations are stored only as references when a public judgment cites them |

Listing metadata per row: date uploaded, case type and number, "(with ...)" tagged matters, court or bench
room, parties as published, and a "Short Description" (usually the operative or held paragraph, written by the
court). Filters: case nature, about 100 case types (e.g. Criminal Miscellaneous, Criminal Revision, Civil
Revision, First Appeal, Writ Petition), number, year, parties, short-description text. Paging is a plain GET
with `start=<offset>`, 50 rows a page.

## 2. robots.txt and terms

- `https://www.supremecourt.gov.bd/robots.txt` (and the identical one on decision.bdcourts.gov.bd):
  `User-agent: * / Allow: / / Disallow: /__seo_pool_refresh__`. Crawling the judgments pages and
  `/resources/documents/*.pdf` is **not disallowed**. It looks like a generic file injected by a hosting
  or SEO layer, so it tells us little about the court's intent.
- No terms of use, copyright notice or reuse policy on supremecourt.gov.bd (home, judgments, SCOB pages).
  decision.bdcourts.gov.bd has a "ব্যবহারের নিয়মাবলী" (terms of use) link and "সর্বস্বত্ত্ব সংরক্ষিত"
  (all rights reserved), but that portal is out of scope.
- **Copyright Act 2023 (Act 34 of 2023)**, read on bdlaws (act-1452):
  - s.2(49)(গ): a work made under a court, tribunal or other judicial authority of Bangladesh is a
    **"সরকারি কর্ম" (government work)**;
  - the Government is its first owner unless agreed otherwise, and s.28 gives government works 60 years
    of copyright from publication;
  - **s.70(1)**: reproduction or publication is not an infringement *"for the purposes and on the
    conditions specified in the rules"*. The old 2000 Act listed its exceptions in the statute itself.
    The 2023 Act moves them into rules, and **I could not find or confirm those rules.**
  - So, unlike India's s.52(1)(q), I found **no express statutory permission** to republish judgments.
    Judgments are published by the court free of charge for public use, and the use here is research,
    retrieval and short quotation with a link. That is a reasonable position, but it is a legal judgment
    for you, not a fact I can verify.

**What I think is allowed, conservatively:** download the court's own public judgments politely; store
them privately for retrieval; show the lawyer only short quotes from the "held" or "ratio" part, with the
court, date, case number and a link to the court's PDF; never republish full text or offer it for download;
never use commercial reports. To remove the doubt, ask the Registrar General or SCOB
(scob@supremecourt.gov.bd, from the bulletin) for written permission. The pilot can run privately meanwhile.

## 3. Other risks found

- **Children and victims.** The Children Act 2013 restricts identifying children, and some criminal and
  family judgments name victims or minors. Proposal: exclude sexual-offence and child cases from the
  pilot; for family cases show the parties only as "A v B" initials on the card. The stored copy keeps
  the parties as published, and only lawyers can see it.
- **Status.** No source tells us whether a judgment was later overruled or reversed on appeal. Every
  precedent card carries "Precedent status not verified (may be overruled) — check before relying".
- **Age.** The archive starts in 2011, so older leading cases are reachable only as citations.
- **Quality.** Some PDFs include the cause-title block in odd reading order (columns), so segmenting
  needs tolerant rules. Bangla judgments exist; e5-small is multilingual, so they can be embedded too.

## 4. Pilot plan (steps 2 to 9, after approval)

1. **Crawler** (`data-scrapper/scraper/precedents/`): one connection, one request every 5 s or more, at
   night Dhaka time, a generic project User-Agent, backoff on 429/5xx, and stop after repeated errors.
   - Pass 1 crawls the ~150 HCD and AD judgment listing pages into a manifest (JSONL: case type and number,
     date, parties, short description, PDF URL).
   - Pass 2 picks candidates by case type plus keywords in the short description, then downloads them.
   - Raw PDFs are stored once (sha256, Last-Modified) under `data-scrapper/data/raw/precedents/`, which
     is git-ignored. Runs are resumable from the manifest and nothing is re-downloaded.
   - Target **300 to 500 judgments**, AD first: NI Act s.138; Penal Code ss.406/420 (breach of trust,
     cheating); CrPC bail (ss.497/498) and quashing (s.561A); family (Family Courts Ordinance 1985,
     dower and maintenance); land (Specific Relief Act, SAT Act, title and partition suits).
2. **Structuring:** rules first.
   - Fields: court and division, bench (the "Present:" block), date, case number, parties, cited reports
     (regex for DLR/BLD/MLR/BLC/SCOB and similar, stored only as citation strings), and Act and section
     references linked to `legal_sections`.
   - Segments: facts / issues / held / ratio / order, from headings and markers such as "In the result",
     "Accordingly", "Hence" and "The Rule is made absolute".
   - The LLM is used only when the rules find no held or order segment: batched, cached by sha256, and
     labelled as AI-segmented.
3. **Storage:** a separate **Neon project** (the free plan now gives 1 GB per project; Supabase's free
   plan gives 500 MB), with pgvector, e5-small (384-dim, same as statutes), and `tsvector` full text.
   - Separate Alembic config and history: one head for the precedents DB, and the main DB keeps one head.
   - The app connects with its own read-only role, with SELECT on approved rows only (a view or RLS on
     `review_status='approved'`); the loader uses a separate writer role.
   - **Size estimate:** 500 judgments x about 25 KB text = about 12 MB text; about 12k chunks x (384-dim
     vector 1.5 KB + HNSW index + tsvector + text) ≈ **80 to 120 MB**, well under 1 GB. The PDFs stay
     out of the database. I will measure it after loading 50 and stop if the projection goes over 500 MB.
4. **Retrieval:** statutes stay as now; add the top precedents that cite the same `legal_sections` or
   match the issue. Only held/ratio segments can be cited, and the verifier checks each quote against
   the stored segment.
5. **UI card:** court, date, case number, citation (SCOB where known), the held quote, a link to the
   court PDF, and the status warning. No win predictions. "No precedent in knowledge base" is replaced
   only when a *verified* precedent is cited.
6. **Approval:** imported judgments start `pending`; a spot-check sample, then bulk approval with a
   recorded note (as for statutes).
7. **Eval:** 20 fact patterns with known relevant judgments **from the ingested set**, labelled by hand
   before the run, measured by recall@10 and the citation-verification pass rate.
8. **Token budget:** at most 3 precedent segments per analysis, each trimmed (about 600 characters).

## 5. Decisions needed before step 2

1. **Legal basis:** go ahead with the private pilot (short quotes and a link only) while asking the
   Supreme Court for written permission, or wait for permission first?
2. **Database:** a second Neon project (recommended: 1 GB free, same tooling), or Supabase?
3. **Sensitive cases:** exclude sexual-offence and child cases, and show family-case parties as initials?
4. **Areas and size:** the five areas above, about 400 judgments, Appellate Division first?

Sources: supremecourt.gov.bd (judgments listings, SCOB page, robots.txt), bdlaws.minlaw.gov.bd/act-print-1452.html
(Copyright Act 2023), neon.com/docs/introduction/free-plan.
