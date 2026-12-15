# Precedent search eval (2026-12-15)

Script: `backend/eval/precedents.py` (read-only, `prec_reader` on the precedents Neon DB; 55 approved judgments).
Patterns: `backend/eval/precedent_patterns.jsonl`, 24 SAMPLE_DATA_NOT_REAL_LAW fact patterns:
- 4 per pilot area, each with the statutes a verified analysis would cite;
- 4 outside the pilot areas (labour, road accident, customs, rent), which must get 0 cards.

Raw output: `backend/eval/results/precedents_2026-12-15.json`.

## Methods

- **Before** (first step-6 version): vector and text RRF, dense similarity ≥ 0.8, top 3, no gate.
- **After**:
  - statute-overlap gate: the judgment must share an Act and section with the verified citations, using the
    structured `statute_refs`;
  - area match: the cited statutes map to the 5 areas, and other areas are dropped;
  - RRF of vector and 'simple' full-text ranks;
  - score cut: keep results ≥ 0.6 × the top score;
  - 0 cards is shown as "No precedent in knowledge base".

## Results

Precision@3 here is **area-level**: a card counts as relevant when the judgment's areas include the
pattern's area. The areas were assigned at structuring from the judgment's full text, independently of the query.

| | Before | After (mentions ≥ 1, cut 0.6, shipped) |
|---|---|---|
| Precision@3 (area-level) | 0.733 (44/60) | **1.0 (35/35)** |
| Out-of-area false-positive cards (4 patterns) | **12** | **0** |
| In-area patterns with 0 cards | 0 | 3 (family) |

Area-level precision overstates the after method, because the area match enforces it. An
**issue-level** reading of the 35 "after" cards (by Claude, not a lawyer) gives:
- 24 on point;
- 5 unclear from the quote;
- 6 off-issue: 5 cheating cards (a service-law writ and an Anti-Corruption Commission revision case
  that mention s.409/420), and 1 contempt case for a 561A pattern.

So issue-level precision is about 0.69 strictly, or 0.83 counting the unclear ones.

| Area | Cards (after) | Issue-level on point |
|---|---|---|
| NI Act 138 | 12 | 12 |
| Bail/561A | 7 | 5 (1 unclear, 1 off-issue) |
| Land | 8 | 6 (2 unclear) |
| Family | 1 | 1 (3 patterns get 0: only 3 family judgments are approved) |
| Cheating/breach of trust | 7 | 0 (2 unclear, 5 off-issue) |

## Tuning tried

- **Score cut 0.0 / 0.6 / 0.8:** 40 / 35 / 30 cards. All are area-relevant; 0.6 drops the weakest tail.
- **Shared-section mentions ≥ 2:** fewer off-issue cheating cards, but the only family card and a land card are
  lost. Kept at 1 (`MIN_MENTIONS`, adjustable).

## Before enabling (recommendations)

1. Cheating/breach of trust: keep the area off, or add more on-point judgments first (5 approved, mostly
   corruption cases).
2. Family: 3 judgments. Coverage needs the wider High Court family crawl.
3. Have a lawyer review the issue-level labels; this eval is not a legal judgment.
