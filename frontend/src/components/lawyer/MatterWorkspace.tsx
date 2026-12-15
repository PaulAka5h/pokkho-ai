"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  cancelDocumentProcessingAction,
  deleteDocumentAction,
  refreshDocumentStatusAction,
  resumeDocumentProcessingAction,
  retryDocumentPagesAction,
} from "@/app/lawyer/actions";
import { AnalysisPanel } from "@/components/lawyer/AnalysisPanel";
import { ClientSummaryPanel } from "@/components/lawyer/ClientSummaryPanel";
import { FactsPanel } from "@/components/lawyer/FactsPanel";
import { HearingsTimeline } from "@/components/lawyer/HearingsTimeline";
import {
  DocumentList,
  HearingUpload,
  SummaryBadge,
  hearingDateLabel,
} from "@/components/lawyer/hearingParts";
import type {
  CaseDocument,
  CaseIntelligence,
  Hearing,
} from "@/lib/api/lawyerTypes";
import type { ClientSummaryVersion } from "@/lib/api/clientSummaries";
import { MAX_DOCUMENT_BYTES, isAllowedDocument } from "@/lib/documents";
import { putFile } from "@/lib/directUpload";
import { runUpload } from "@/lib/uploadFlow";
import { PendingLink } from "@/components/ui/PendingLink";
import {
  format,
  numberFor,
  pick,
  type Dictionary,
  type Language,
} from "@/lib/i18n";

export type WorkspaceTab = "hearings" | "documents" | "facts" | "analysis" | "summary";
export type WorkspaceNotice = {
  status: "ok" | "error" | "NOT_CONFIGURED" | "quote_not_found";
  detail: string;
} | null;

const TABS: WorkspaceTab[] = ["hearings", "documents", "facts", "analysis", "summary"];

export function MatterWorkspace({
  caseId,
  hearings,
  initialDocuments,
  language,
  copy,
  locked,
  error,
  intelligence,
  demo,
  initialTab,
  notice,
  hearingId,
  clientSummaries,
  summaryCopy,
}: {
  caseId: string;
  hearings: Hearing[];
  initialDocuments: CaseDocument[];
  language: Language;
  copy: Dictionary["caseDetail"];
  locked: boolean;
  error: "hearing" | "note" | null;
  intelligence: CaseIntelligence;
  demo: boolean;
  initialTab: WorkspaceTab;
  notice: WorkspaceNotice;
  hearingId?: string;
  clientSummaries: ClientSummaryVersion[];
  summaryCopy: Dictionary["clientSummary"];
}) {
  const router = useRouter();
  const [tab, setTab] = useState<WorkspaceTab>(initialTab);
  const [caseDocuments, setCaseDocuments] = useState(initialDocuments);
  const hearingByDocument = Object.fromEntries(
    caseDocuments.flatMap((document) => {
      const hearing = hearings.find((item) => item.id === document.hearingId);
      return hearing ? [[document.id, hearingDateLabel(hearing.date, language)]] : [];
    }),
  );
  const [uploadErrors, setUploadErrors] = useState<Record<string, string>>({});
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  // An action (fact save/confirm/reject, ...) just redirected here with its outcome:
  // fetch the page once more so a reused client-cache render can never show the old data.
  const noticeKey = notice ? `${notice.status}:${notice.detail}` : null;
  useEffect(() => {
    if (noticeKey) router.refresh();
  }, [noticeKey, router]);

  useEffect(() => {
    const pending = timers.current;
    // Documents still being read when the page loads: poll them for progress.
    initialDocuments
      .filter((document) => document.status === "processing")
      .forEach((document) => {
        pending.push(setTimeout(() => void refreshStatus(document.id), 1500));
      });
    return () => pending.forEach(clearTimeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function refreshStatus(documentId: string) {
    const progress = await refreshDocumentStatusAction(caseId, documentId, "ready");
    if (!progress) return;
    setCaseDocuments((items) =>
      items.map((item) =>
        item.id === documentId
          ? {
              ...item,
              status: progress.status,
              pagesDone: progress.pagesDone,
              pagesTotal: progress.pagesTotal,
              etaSeconds: progress.etaSeconds,
              failedPages: progress.failedPages,
            }
          : item,
      ),
    );
    if (progress.status === "processing" || progress.status === "cancelling") {
      timers.current.push(setTimeout(() => void refreshStatus(documentId), 3000));
    }
  }

  async function handleUpload(hearingId: string, files: File[]) {
    if (files.length === 0) return;

    const messages = new Set<string>();
    for (const file of files) {
      if (!isAllowedDocument(file.name, file.type)) {
        messages.add(copy.uploadTypeError);
      }
      if (file.size > MAX_DOCUMENT_BYTES) {
        messages.add(copy.uploadSizeError);
      }
    }

    const errors = [...messages];
    setUploadErrors((previous) => ({
      ...previous,
      [hearingId]: errors.join(" "),
    }));
    if (errors.length > 0) return;

    const pending: CaseDocument[] = files.map((file) => ({
      id: `temp-${crypto.randomUUID()}`,
      hearingId,
      name: file.name,
      size: file.size,
      mimeType: file.type,
      status: "uploading",
    }));
    setCaseDocuments((items) => [...items, ...pending]);

    await Promise.all(
      files.map(async (file, index) => {
        const outcome = await runUpload<CaseDocument, File>(file, caseId, hearingId, copy, {
          fetchFn: (url, init) => fetch(url, init),
          putFile,
          onProgress: (percent) =>
            setCaseDocuments((items) =>
              items.map((item) =>
                item.id === pending[index].id ? { ...item, uploadProgress: percent } : item,
              ),
            ),
        });
        const saved = outcome.ok ? outcome.document : null;
        const message = outcome.ok ? "" : outcome.message;

        if (!saved) {
          // Nothing was added to the case, so the placeholder row goes and the reason is shown.
          setCaseDocuments((items) => items.filter((item) => item.id !== pending[index].id));
          setUploadErrors((previous) => ({
            ...previous,
            [hearingId]: previous[hearingId]?.includes(message)
              ? previous[hearingId]
              : [previous[hearingId], message].filter(Boolean).join(" "),
          }));
          return;
        }

        setCaseDocuments((items) =>
          items.map((item) => (item.id === pending[index].id ? saved : item)),
        );
        if (saved.status === "processing") {
          timers.current.push(setTimeout(() => void refreshStatus(saved.id), 1400));
        }
      }),
    );
  }

  async function handleDelete(document: CaseDocument) {
    const result = await deleteDocumentAction(caseId, document.id);
    if (result?.status === "ok") {
      setCaseDocuments((items) => items.filter((item) => item.id !== document.id));
      router.refresh(); // facts of the document are rejected or marked: reload them
    } else {
      setUploadErrors((previous) => ({ ...previous, [document.hearingId]: copy.deleteFailed }));
    }
  }

  async function handleCancel(document: CaseDocument) {
    setCaseDocuments((items) =>
      items.map((item) => (item.id === document.id ? { ...item, status: "cancelling" } : item)),
    );
    await cancelDocumentProcessingAction(caseId, document.id);
    timers.current.push(setTimeout(() => void refreshStatus(document.id), 1500));
  }

  async function handleResume(document: CaseDocument) {
    setCaseDocuments((items) =>
      items.map((item) => (item.id === document.id ? { ...item, status: "processing" } : item)),
    );
    await resumeDocumentProcessingAction(caseId, document.id);
    timers.current.push(setTimeout(() => void refreshStatus(document.id), 1500));
  }

  async function handleRetry(document: CaseDocument) {
    if (document.failedPages && document.failedPages.length > 0) {
      const progress = await retryDocumentPagesAction(caseId, document.id);
      if (progress) {
        setCaseDocuments((items) =>
          items.map((item) =>
            item.id === document.id
              ? { ...item, status: progress.status, pagesDone: progress.pagesDone, failedPages: progress.failedPages }
              : item,
          ),
        );
        timers.current.push(setTimeout(() => void refreshStatus(document.id), 1500));
        return;
      }
    }
    setCaseDocuments((items) =>
      items.map((item) =>
        item.id === document.id ? { ...item, status: "processing" } : item,
      ),
    );
    timers.current.push(setTimeout(() => void refreshStatus(document.id), 1400));
  }

  const tabClass = (active: boolean) =>
    `rounded-md px-3 py-1.5 text-[10px] font-bold transition-colors ${
      active
        ? "bg-[var(--color-deep)] text-white"
        : "text-[color:var(--color-muted)] hover:text-[color:var(--color-deep)]"
    }`;

  return (
    <div className="col-span-full">
      <div
        className="mb-3 inline-flex items-center gap-1 rounded-lg border border-[color:var(--color-border)] bg-[color:var(--color-surface)] p-1"
        role="tablist"
      >
        {TABS.map((item) => (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={tab === item}
            className={tabClass(tab === item)}
            onClick={() => {
              setTab(item);
              const url = new URL(window.location.href);
              url.searchParams.set("tab", item);
              if (hearingId) url.searchParams.set("hearing", hearingId);
              router.replace(`${url.pathname}?${url.searchParams.toString()}`, { scroll: false });
            }}
          >
            {item === "hearings" || item === "documents" || item === "summary"
              ? copy.tabs[item]
              : copy.ai.tabs[item]}
          </button>
        ))}
      </div>

      {notice ? (
        <p
          className={notice.status === "ok" ? "mock-note" : "form-error"}
          role={notice.status === "ok" ? "status" : "alert"}
        >
          {notice.status === "ok"
            ? notice.detail === "unchanged"
              ? copy.ai.analysisUnchanged
              : [copy.ai.done, notice.detail].filter(Boolean).join(" ")
            : notice.status === "quote_not_found"
              ? copy.ai.quoteNotFound
              : notice.status === "NOT_CONFIGURED"
              ? demo
                ? copy.ai.demoOnly
                : copy.ai.notConfigured
              : format(copy.ai.failed, { detail: notice.detail })}
        </p>
      ) : null}

      {tab === "summary" ? (
        <ClientSummaryPanel
          caseId={caseId}
          versions={clientSummaries}
          language={language}
          copy={summaryCopy}
          aiCopy={copy.ai}
          locked={locked}
          demo={demo}
        />
      ) : tab === "facts" ? (
        <FactsPanel
          caseId={caseId}
          groups={intelligence.factGroups}
          hearingByDocument={hearingByDocument}
          language={language}
          copy={copy.ai}
          locked={locked || demo}
          quoteErrorFactId={notice?.status === "quote_not_found" ? notice.detail : null}
        />
      ) : tab === "analysis" ? (
        <AnalysisPanel
          caseId={caseId}
          intelligence={intelligence}
          documents={caseDocuments
            .filter((document) => document.status === "ready")
            .map((document) => ({ id: document.id, label: document.name }))}
          hearings={hearings.map((hearing) => ({
            id: hearing.id,
            label: format(copy.ai.provenance.hearingN, { number: numberFor(language, hearing.number) }),
          }))}
          language={language}
          copy={copy.ai}
          locked={locked}
          demo={demo}
        />
      ) : tab === "hearings" ? (
        <HearingsTimeline
          caseId={caseId}
          hearings={hearings}
          documents={caseDocuments}
          uploadErrors={uploadErrors}
          language={language}
          copy={copy}
          locked={locked}
          error={error}
          onUpload={handleUpload}
          onRetry={handleRetry}
          onCancel={locked || demo ? undefined : handleCancel}
          onResume={locked || demo ? undefined : handleResume}
          onDelete={locked || demo ? undefined : handleDelete}
          reassessments={intelligence.reassessments}
          demo={demo}
        />
      ) : (
        <div className="panel col-span-full">
          <div className="panel-head">
            <div>
              <h2>{copy.documentsTitle}</h2>
              <p>{copy.documentsSub}</p>
            </div>
            <span className="count-chip">
              {format(copy.documentsCount, {
                count: numberFor(language, caseDocuments.length),
              })}
            </span>
          </div>

          {demo ? (
            <p className="mt-3 rounded-md border border-dashed border-[color:var(--color-border)] bg-[color:var(--color-surface)] px-3 py-2 text-[9px] leading-relaxed text-[color:var(--color-muted)]">
              {copy.documentsMock}
            </p>
          ) : null}

          {hearings.length === 0 ? (
            <p className="mt-4 text-[10px] text-[color:var(--color-muted)]">
              {copy.noHearings}
            </p>
          ) : (
            <div className="mt-4 grid gap-4">
              {hearings.map((hearing) => (
                <section
                  key={hearing.id}
                  className="border-t border-[color:var(--color-border)] pt-4 first:border-0 first:pt-0"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-[11px] font-bold text-[color:var(--color-ink)]">
                        {format(copy.hearing, {
                          number: numberFor(language, hearing.number),
                        })}
                      </h3>
                      <p className="mt-0.5 text-[9px] text-[color:var(--color-muted)]">
                        {hearingDateLabel(hearing.date, language)} ·{" "}
                        {pick(hearing.court, language)}
                      </p>
                    </div>
                    <SummaryBadge status={hearing.summaryStatus} copy={copy} />
                    <PendingLink
                      className="text-[8px] font-bold text-[color:var(--color-deep)] underline underline-offset-2"
                      href={`/lawyer/matters/${caseId}/hearings/${hearing.id}/summary`}
                      pendingText={copy.loadingSummary}
                    >
                      {copy.viewSummary}
                    </PendingLink>
                  </div>

                  <DocumentList
                    documents={caseDocuments.filter(
                      (document) => document.hearingId === hearing.id,
                    )}
                    language={language}
                    copy={copy}
                    onRetry={handleRetry}
                    onCancel={locked || demo ? undefined : handleCancel}
                    onResume={locked || demo ? undefined : handleResume}
                    onDelete={locked || demo ? undefined : handleDelete}
                    share={locked || demo ? undefined : { caseId, tab: "documents" }}
                  />

                  {!locked ? (
                    <HearingUpload
                      hearingId={hearing.id}
                      copy={copy}
                      error={uploadErrors[hearing.id]}
                      onUpload={handleUpload}
                    />
                  ) : null}
                </section>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
