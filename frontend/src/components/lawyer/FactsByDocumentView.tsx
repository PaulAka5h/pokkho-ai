"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  cancelExtractionAction,
  confirmVerifiedFactsAction,
  extractFactsAction,
  resumeExtractionAction,
} from "@/app/lawyer/actions";
import { FactItem } from "@/components/lawyer/FactItem";
import { inputClass, type AiCopy } from "@/components/lawyer/aiParts";
import type {
  CaseFact,
  FactCategory,
  FactCounts,
  FactGroup,
  FactsByDocument,
  FactReview,
} from "@/lib/api/lawyerTypes";
import {
  factsDocumentFilter,
  MANUAL_FACT_FILTER,
  withFactsDocumentFilter,
} from "@/lib/factsDocumentFilter";
import { format, numberFor, type Language } from "@/lib/i18n";

type StatusFilter = "active" | "all" | FactReview;
const CATEGORIES: FactCategory[] = [
  "act_or_omission",
  "party",
  "date",
  "place",
  "document",
  "relief_sought",
  "other",
];
const MANUAL = MANUAL_FACT_FILTER;

function dateLabel(value: string, language: Language) {
  return new Intl.DateTimeFormat(language === "bn" ? "bn-BD" : "en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Dhaka",
  }).format(new Date(value));
}

function CountsLine({ counts, copy, language }: { counts: FactCounts; copy: AiCopy; language: Language }) {
  return (
    <span className="text-[9px] text-[color:var(--color-muted)]">
      {format(copy.byDocument.counts, {
        total: numberFor(language, counts.total),
        draft: numberFor(language, counts.draft),
        confirmed: numberFor(language, counts.confirmed),
        rejected: numberFor(language, counts.rejected),
      })}
    </span>
  );
}

function DocumentActions({
  caseId,
  group,
  copy,
  language,
  locked,
}: {
  caseId: string;
  group: FactGroup;
  copy: AiCopy;
  language: Language;
  locked: boolean;
}) {
  const { extraction, document } = group;
  const t = copy.byDocument;
  const done = extraction.state === "done";
  const running = extraction.state === "running";
  const paused = extraction.state === "paused_quota";
  const partial = extraction.state === "partial";
  const cancelling = extraction.state === "cancelling";
  const cancelled = extraction.state === "cancelled";
  const percent =
    extraction.pagesTotal > 0
      ? Math.min(100, Math.round((extraction.pagesDone / extraction.pagesTotal) * 100))
      : 0;
  const pages = {
    done: numberFor(language, extraction.pagesDone),
    total: numberFor(language, extraction.pagesTotal),
  };
  const statusLabel = running
    ? t.statusRunning
    : paused
      ? t.statusPaused
      : cancelling
        ? t.statusCancelling
        : cancelled
          ? t.statusCancelled
          : null;
  const verifiedDrafts = group.facts.filter(
    (fact) =>
      fact.review === "draft" &&
      fact.statementType === "document_says" &&
      fact.sources.length > 0 &&
      fact.sources.every((source) => source.verification === "verified"),
  ).length;
  const label = done
    ? format(t.extractedOn, { date: dateLabel(extraction.extractedAt ?? "", language) })
    : cancelling
      ? t.extractCancelling
      : cancelled
        ? format(t.extractCancelled, pages)
        : paused
      ? format(t.extractPaused, {
          done: numberFor(language, extraction.pagesDone),
          total: numberFor(language, extraction.pagesTotal),
        })
    : running
      ? extraction.pagesTotal > 0
        ? format(t.extractPages, {
            done: numberFor(language, extraction.pagesDone),
            total: numberFor(language, extraction.pagesTotal),
          })
        : t.extractRunning
      : partial
        ? format(t.extractPartial, {
            failed: numberFor(language, extraction.failedChunks),
          })
      : !document.ready
        ? t.notReady
        : extraction.state === "outdated"
          ? t.extractNewVersion
          : t.extractButton;

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <form action={extractFactsAction}>
        <input type="hidden" name="caseId" value={caseId} />
        <input type="hidden" name="documentId" value={document.id} />
        <button
          className="outline-button small"
          type="submit"
          disabled={locked || done || partial || running || paused || cancelling || cancelled || !document.ready}
        >
          {label}
        </button>
      </form>
      {statusLabel ? (
        <span
          className="rounded-full bg-[color:var(--color-surface)] px-2 py-0.5 text-[8px] font-bold text-[color:var(--color-muted)]"
          role="status"
        >
          {statusLabel}
        </span>
      ) : null}
      {(running || paused || cancelling) && extraction.pagesTotal > 0 ? (
        <div
          className="h-1.5 w-24 overflow-hidden rounded-full bg-[color:var(--color-surface)]"
          role="progressbar"
          aria-valuenow={percent}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full bg-[var(--color-deep)]" style={{ width: `${percent}%` }} />
        </div>
      ) : null}
      {(running || paused) && !locked ? (
        <form
          action={cancelExtractionAction}
          onSubmit={(event) => {
            if (!window.confirm(t.cancelConfirm)) event.preventDefault();
          }}
        >
          <input type="hidden" name="caseId" value={caseId} />
          <input type="hidden" name="documentId" value={document.id} />
          <button className="outline-button small" type="submit">
            {t.cancel}
          </button>
        </form>
      ) : null}
      {cancelled && !locked ? (
        <>
          <form action={resumeExtractionAction}>
            <input type="hidden" name="caseId" value={caseId} />
            <input type="hidden" name="documentId" value={document.id} />
            <button className="outline-button small" type="submit">
              {t.resume}
            </button>
          </form>
          <form
            action={extractFactsAction}
            onSubmit={(event) => {
              if (!window.confirm(t.reextractConfirm)) event.preventDefault();
            }}
          >
            <input type="hidden" name="caseId" value={caseId} />
            <input type="hidden" name="documentId" value={document.id} />
            <input type="hidden" name="replaceDrafts" value="1" />
            <button className="outline-button small" type="submit">
              {t.restart}
            </button>
          </form>
        </>
      ) : null}
      {(done || partial) && !locked ? (
        <form
          action={extractFactsAction}
          onSubmit={(event) => {
            if (!window.confirm(t.reextractConfirm)) event.preventDefault();
          }}
        >
          <input type="hidden" name="caseId" value={caseId} />
          <input type="hidden" name="documentId" value={document.id} />
          <input type="hidden" name="replaceDrafts" value="1" />
          <button className="outline-button small" type="submit">
            {t.reextract}
          </button>
        </form>
      ) : null}
      {!locked && verifiedDrafts > 0 ? (
        <form action={confirmVerifiedFactsAction}>
          <input type="hidden" name="caseId" value={caseId} />
          <input type="hidden" name="documentId" value={document.id} />
          <button className="primary-button fit" type="submit">
            {format(t.confirmVerified, { count: numberFor(language, verifiedDrafts) })}
          </button>
        </form>
      ) : null}
    </div>
  );
}

export function FactsByDocumentView({
  caseId,
  groups,
  hearingByDocument,
  language,
  copy,
  locked,
  quoteErrorFactId,
}: {
  caseId: string;
  groups: FactsByDocument;
  hearingByDocument: Record<string, string>;
  language: Language;
  copy: AiCopy;
  locked: boolean;
  quoteErrorFactId: string | null;
}) {
  const t = copy.byDocument;
  const router = useRouter();
  const searchParams = useSearchParams();
  const anyRunning = groups.documents.some(
    (group) =>
      group.extraction.state === "running" ||
      group.extraction.state === "paused_quota" ||
      group.extraction.state === "cancelling",
  );
  useEffect(() => {
    if (!anyRunning) return;
    const timer = setInterval(() => router.refresh(), 4000); // the worker commits every part as it goes
    return () => clearInterval(timer);
  }, [anyRunning, router]);
  const [status, setStatus] = useState<StatusFilter>("active");
  const [category, setCategory] = useState<FactCategory | "all">("all");

  const names = useMemo(
    () => new Map(groups.documents.map((group) => [group.document.id, group.document.title || group.document.filename])),
    [groups.documents],
  );
  const documentFilter = factsDocumentFilter(searchParams.toString(), [...names.keys()]);
  const setDocumentFilter = (selected: string) => {
    const url = new URL(window.location.href);
    url.search = withFactsDocumentFilter(url.search, selected);
    router.replace(`${url.pathname}${url.search}${url.hash}`, { scroll: false });
  };
  const documentName = (id: string | null) => (id ? (names.get(id) ?? null) : null);

  const matches = (fact: CaseFact) =>
    (status === "all" || (status === "active" ? fact.review !== "lawyer_rejected" : fact.review === status)) &&
    (category === "all" || fact.category === category);

  const sections = [
    ...groups.documents.map((group) => ({
      key: group.document.id,
      group,
      facts: group.facts.filter(matches),
    })),
  ].filter((section) => documentFilter === "all" || documentFilter === section.key);
  const manualFacts = groups.manual.facts.filter(matches);
  const showManual = documentFilter === "all" || documentFilter === MANUAL;
  const anyVisible = sections.some((section) => section.facts.length > 0) || (showManual && manualFacts.length > 0);

  return (
    <div>
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <label className="block" htmlFor="facts-filter-document">
          <span className="field-label">{t.filterDocument}</span>
          <select
            id="facts-filter-document"
            className={`${inputClass} h-10`}
            value={documentFilter}
            onChange={(event) => setDocumentFilter(event.target.value)}
          >
            <option value="all">{t.all}</option>
            {groups.documents.map((group) => (
              <option key={group.document.id} value={group.document.id}>
                {group.document.title || group.document.filename}
              </option>
            ))}
            <option value={MANUAL}>{t.manualGroup}</option>
          </select>
        </label>
        <label className="block" htmlFor="facts-filter-status">
          <span className="field-label">{t.filterStatus}</span>
          <select
            id="facts-filter-status"
            className={`${inputClass} h-10`}
            value={status}
            onChange={(event) => setStatus(event.target.value as StatusFilter)}
          >
            <option value="active">{t.statusActive}</option>
            <option value="all">{t.all}</option>
            <option value="draft">{copy.review.draft}</option>
            <option value="lawyer_reviewed">{copy.review.lawyer_reviewed}</option>
            <option value="lawyer_rejected">{copy.review.lawyer_rejected}</option>
          </select>
        </label>
        <label className="block" htmlFor="facts-filter-category">
          <span className="field-label">{t.filterCategory}</span>
          <select
            id="facts-filter-category"
            className={`${inputClass} h-10`}
            value={category}
            onChange={(event) => setCategory(event.target.value as FactCategory | "all")}
          >
            <option value="all">{t.all}</option>
            {CATEGORIES.map((item) => (
              <option key={item} value={item}>
                {copy.categories[item]}
              </option>
            ))}
          </select>
        </label>
      </div>

      {!anyVisible && groups.documents.length > 0 ? (
        <p className="mt-3 text-[10px] text-[color:var(--color-muted)]">{t.noMatch}</p>
      ) : null}

      {sections.map(({ key, group, facts }) => {
        const { document, extraction } = group;
        const hearing = hearingByDocument[document.id];
        return (
          <details key={key} open className="mt-4 rounded-[10px] border border-[color:var(--color-border)] px-3 py-2">
            <summary className="cursor-pointer list-none">
              <span className="text-[12px] font-bold text-[color:var(--color-ink)]">
                {document.title || document.filename}
              </span>
              {document.deleted ? (
                <span className="ml-2 rounded-full bg-[#f6e7e4] px-2 py-0.5 text-[8px] font-bold text-[#a33a2a]">
                  {copy.documentDeleted}
                </span>
              ) : null}
              <span className="ml-2 count-chip">{numberFor(language, group.counts.total)}</span>
              <span className="mt-1 block text-[9px] text-[color:var(--color-muted)]">
                {[
                  format(t.uploadedOn, { date: dateLabel(document.uploadedAt, language) }),
                  hearing ? format(t.hearingOf, { hearing }) : null,
                  document.pageCount !== null
                    ? format(t.pageCount, { count: numberFor(language, document.pageCount) })
                    : null,
                  extraction.state === "none"
                    ? t.notExtracted
                    : format(t.extractedOn, { date: dateLabel(extraction.extractedAt ?? "", language) }),
                  extraction.state !== "none"
                    ? extraction.model
                      ? format(t.extractedWith, { model: extraction.model })
                      : t.extractedMock
                    : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <CountsLine counts={group.counts} copy={copy} language={language} />
            </summary>
            <DocumentActions caseId={caseId} group={group} copy={copy} language={language} locked={locked} />
            {facts.length === 0 ? (
              <p className="mt-3 text-[10px] text-[color:var(--color-muted)]">
                {group.counts.total === 0 ? t.noFactsInDocument : t.noMatch}
              </p>
            ) : (
              <ul className="mt-2">
                {facts.map((fact) => (
                  <FactItem
                    key={fact.id}
                    caseId={caseId}
                    fact={fact}
                    language={language}
                    copy={copy}
                    locked={locked}
                    quoteError={fact.id === quoteErrorFactId}
                    documentName={documentName}
                  />
                ))}
              </ul>
            )}
          </details>
        );
      })}

      {showManual && (groups.manual.counts.total > 0 || groups.documents.length === 0) ? (
        <details open className="mt-4 rounded-[10px] border border-[color:var(--color-border)] px-3 py-2">
          <summary className="cursor-pointer list-none">
            <span className="text-[12px] font-bold text-[color:var(--color-ink)]">{t.manualGroup}</span>
            <span className="ml-2 count-chip">{numberFor(language, groups.manual.counts.total)}</span>
            <span className="mt-1 block text-[9px] text-[color:var(--color-muted)]">{t.manualHint}</span>
            <CountsLine counts={groups.manual.counts} copy={copy} language={language} />
          </summary>
          {manualFacts.length === 0 ? (
            <p className="mt-3 text-[10px] text-[color:var(--color-muted)]">
              {groups.manual.counts.total === 0 ? copy.factsEmpty : t.noMatch}
            </p>
          ) : (
            <ul className="mt-2">
              {manualFacts.map((fact) => (
                <FactItem
                  key={fact.id}
                  caseId={caseId}
                  fact={fact}
                  language={language}
                  copy={copy}
                  locked={locked}
                  quoteError={fact.id === quoteErrorFactId}
                  documentName={documentName}
                />
              ))}
            </ul>
          )}
        </details>
      ) : null}
    </div>
  );
}
