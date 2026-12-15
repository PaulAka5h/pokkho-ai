# PokkhoAI

**AI decision support for lawyers in Bangladesh.** A lawyer uploads case documents. PokkhoAI extracts the facts, finds the relevant Bangladeshi law with citations, maps out strategy and likely opposing moves, and prepares a plain Bangla summary the client sees only after the lawyer approves it.

## Problem

- A case file can run to hundreds of scanned pages in Bangla and English.
- Finding the right section, tracking hearings and preparing for the other side is slow, manual work.
- Clients often do not understand where their case stands.
- General chatbots can cite law that does not exist, and are not built around a case file or lawyer approval.

## Solution

1. Upload PDF or image documents (up to 100 MB and 1,000 pages).
2. The system reads them (text extraction, Bangla and English OCR) and extracts facts.
3. The lawyer confirms the facts.
4. AI analysis retrieves relevant statute sections and checks citations.
5. A strategy tree shows our moves, opposing arguments, counters and remaining risks.
6. A Bangla-first client summary is drafted; the lawyer edits, approves and shares it.

**Principle: AI drafts, the lawyer decides.** It does not decide cases, predict a winning percentage or guarantee results.

## Try it

Demo accounts with sample data only. Please do not upload real documents. The server runs on a free plan and may take about a minute to wake.

| Role | Email | Password |
|---|---|---|
| Lawyer | testuser@gmail.com | Abcd@12345678 |
| Client | test@outlook.com | abcd1234567890 |

As the lawyer: open **Today**, open a matter, view its documents and facts, run analysis, build strategy, create a client summary and share it. Then log in as the client to see only what was approved.

## Features

| Feature | Status |
|---|---|
| Lawyer and client dashboards, Bangla and English | Live |
| Cases, hearings, client accounts, team members | Live |
| Large uploads direct to storage, with progress, cancel and resume | Live |
| Fact extraction grouped by document, with quotes checked against page text | Live |
| Hybrid legal search and cited case analysis | Live |
| Strategy tree (2 to 3 moves deep) with versions | Live |
| Hearing updates and reassessment | Live |
| Analysis history, comparison and "outdated" warnings | Live |
| Bangla client summary with number checks, lawyer approval and PDF | Live |
| Today workspace: hearings, deadlines, tasks, priority score, daily digest | Live |
| Lawyer profile with admin-reviewed verification | Live |
| AI usage tracking and per-organization token budgets | Live |
| SMS and email notifications | Not enabled |
| Malware scanning of uploads | Planned |
| On-premise installation for law firms | Planned |

## How it works

```
Documents -> Text / OCR -> Facts -> Lawyer confirms
                                         |
Bangladesh statutes -> Hybrid search -> Cited analysis -> Strategy tree
                                         |
                          Bangla summary -> Lawyer approves -> Client
```

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 (Vercel) |
| Backend | Python, FastAPI, background worker (Render) |
| Database | PostgreSQL with pgvector and row-level security (Neon) |
| Files | S3-compatible object storage (Backblaze B2) |
| Search | multilingual-e5-small embeddings + full-text search, rank fusion, query rewriting |
| OCR | Tesseract, Bengali and English |
| AI models | Provider chain: Groq, OpenRouter, Gemini, with automatic failover |

## Responsible AI

- Only facts the lawyer confirms are used in analysis.
- Citations are checked by code; unverified ones are marked as such.
- If no relevant law is found, the system says so.
- If every AI provider fails, nothing is saved. No placeholder answer is shown.
- Numbers, dates and section numbers in client summaries are checked against case data.
- Each analysis records which documents, facts and model produced it.
- Clients never see draft analysis or strategy.

## Knowledge base and evaluation

- 1,176 Acts from bdlaws.minlaw.gov.bd, 39,587 searchable chunks. The bulk import was spot-checked, not fully reviewed by a lawyer.
- Retrieval test on the full corpus, 22 November 2026, one run, 60 queries: the expected law was in the top 10 results for **85%** (Bangla 80%, English 87%).
- After a token optimization on 14 December, input tokens on existing flows fell 53% on a synthetic test case (test model, not a live provider).
- Not yet measured: end-to-end answer quality with the current live provider chain, and review by practising lawyers at scale.

## Security and privacy

- Argon2id password hashing, server-side sessions, optional MFA for lawyers.
- Row-level security isolates each case; clients see only their own approved items.
- Upload type, size and duplicate checks; audit log for sensitive actions.
- **The current demo uses free third-party services and is for sample data only.** Real client files need paid, contracted providers or an on-premise install.

## Current limits

- Free hosting: slow first request and limited AI quota.
- No malware scanner yet.
- OCR has no AI vision fallback, so poor scans may need manual review.
- AI output is a draft and can be wrong.

## Early feedback

LLB students and law graduates from our network tried PokkhoAI, created accounts and said it would be helpful. This is early, informal feedback, not a measured pilot.

## Market

Bangladesh has roughly 80,000 lawyers (estimate reported by Dhaka Tribune). Reaching 1% means about 800 paying lawyers; 5% means about 4,000. Clients use the portal free.

## Business model (proposed, not yet validated)

| Customer | Offer | Proposed price |
|---|---|---|
| Individual lawyer | Cloud subscription | ৳1,500 per month |
| Chamber (5+ lawyers) | Cloud, shared cases | ৳1,200 per lawyer per month |
| Law firm with sensitive data | Installed on the firm's own server | ৳5 lakh setup + ৳50,000 per month |
| Client | Portal | Free |

**On-premise:** for firms that cannot put files on an outside server, the database, documents and AI model would run inside their office. The code can already call a local model through Ollama, but we have not tested a full on-premise setup. Server hardware is extra.

**Other countries:** the workflow can be reused with another legal knowledge base, for example India or European countries. Each needs its own law sources, language testing and legal and privacy review.

## Costs and path to profit (planning estimates, assuming ৳122 = US$1)

**Per active lawyer per month:** AI about ৳210 (assumes 1.5M input and 0.5M output tokens at $0.30 and $2.50 per million), hosting and storage about ৳100, payment fees about ৳30. Total about **৳340**, leaving about ৳1,160 from a ৳1,500 subscription.

**Early fixed costs per month:** six team stipends ৳1.5 lakh, marketing ৳40,000, base servers ৳40,000, legal and compliance ৳20,000. Total **৳2.5 lakh**.

| Paying lawyers | Revenue / month | Result / month |
|---|---|---|
| 100 | ৳1.5 lakh | loss of about ৳1.3 lakh |
| 300 | ৳4.5 lakh | profit of about ৳1 lakh |
| 1,000 (fixed costs raised to ৳6 lakh) | ৳15 lakh | profit of about ৳5.6 lakh |

Break-even is about **216 paying lawyers**. Five on-premise firms paying the monthly fee would also cover early fixed costs, before their support costs.

**Investment sought: about ৳65 lakh (about US$53,000)** for 18 months: operations ৳45 lakh, security audit and legal review ৳5 lakh, test server hardware ৳4 lakh, company setup ৳1 lakh, contingency ৳10 lakh.

**At very large scale**, one million active users at the same AI usage as a lawyer would cost about US$1.7 million a month in model fees alone, so pricing, caching, smaller models and self-hosting must be proven first.

## Roadmap

- **Next:** lawyer review of answers, structured pilot with a few chambers, paid AI providers.
- **6 months:** malware scanning, bKash and card payments, first on-premise trial.
- **12 months and later:** court-specific workflows, then a second country.

## Team Alu.exe

| Photo | Name | Role |
|---|---|---|
| ![Madhab Krishna Paul Akash](/team/akash.jpg) | Madhab Krishna Paul Akash | Team Leader |
| ![Shifat Al Mamun](/team/shifat.jpg) | Shifat Al Mamun | Documentation Expert |
| ![S.M Danial](/team/danial.jpg) | S.M Danial | Domain Expert |
| ![Zinain Afrin Elma](/team/elma.jpg) | Zinain Afrin Elma | Product/UX Designer |
| ![MD. All Arafath Sojib](/team/arafath.jpg) | MD. All Arafath Sojib | Full-Stack Developer |
| ![Al Housna Kasatna](/team/housna.jpg) | Al Housna Kasatna | AI/ML Engineer |

*PokkhoAI gives legal information and drafting support, not legal advice.*
