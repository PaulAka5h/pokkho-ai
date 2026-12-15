"use server";

import { refresh, revalidatePath } from "next/cache";
import { removeProfilePhoto, uploadProfilePhoto } from "@/lib/api/lawyerProfile";
import { redirect } from "next/navigation";
import {
  addFact,
  addHearing,
  addHearingNote,
  approveHearingSummary,
  confirmFact,
  confirmVerifiedFacts,
  editFact,
  createClient,
  createMatter,
  editMatter,
  cancelDocumentWork,
  deleteDocument,
  extractFacts,
  resumeDocumentWork,
  getDocumentStatus,
  retryDocumentPages,
  getHearingSummary,
  linkClientToCase,
  rejectFact,
  resetClientPassword,
  runAnalysis,
  runStrategy,
  saveHearingSummaryVersion,
  setDocumentShared,
  setMatterArchived,
  submitHearingUpdate,
  uploadDocument,
  type ActionResult,
  type CaseDocument,
  type ClaimType,
  type CreateClientState,
  type DocumentProgress,
  type DocumentStatus,
  type FactCategory,
  type MatterStatus,
  type ResetPasswordState,
  type SummarySection,
  type Verification,
} from "@/lib/api/lawyer";
import { dictionaries, format } from "@/lib/i18n";
import { getLanguage } from "@/lib/language";
import { getSession } from "@/lib/session";
import { editLocalized } from "@/lib/summaryNotes";

const claimTypes: ClaimType[] = [
  "document",
  "lawyer",
  "ai",
  "assumption",
];
const verifications: Verification[] = ["verified", "unverified"];

function summaryPath(caseId: string, hearingId: string) {
  return `/lawyer/matters/${encodeURIComponent(caseId)}/hearings/${encodeURIComponent(hearingId)}/summary`;
}

async function requireLawyer() {
  const session = await getSession();
  if (!session || session.role !== "lawyer") redirect("/lawyer/login");
}

export async function createMatterAction(formData: FormData) {
  await requireLawyer();
  const matter = await createMatter({
    title: String(formData.get("title") ?? ""),
    court: String(formData.get("court") ?? ""),
    caseType: String(formData.get("caseType") ?? ""),
    clientId: String(formData.get("clientId") ?? ""),
  });

  if (!matter) redirect("/lawyer/matters/new?error=1");

  revalidatePath("/lawyer/matters");
  revalidatePath("/lawyer/dashboard");
  redirect("/lawyer/matters");
}

const MATTER_STATUSES: MatterStatus[] = ["active", "on_hold", "closed"];

/** Pages that show case data; revalidated after any case change. */
function revalidateMatter(caseId: string) {
  revalidatePath(`/lawyer/matters/${caseId}`);
  revalidatePath("/lawyer/matters");
  revalidatePath("/lawyer/dashboard");
  revalidatePath("/client/dashboard");
}

/** Edit title, case type, court and status (audit-logged by the backend). */
export async function editMatterAction(formData: FormData) {
  await requireLawyer();
  const caseId = String(formData.get("caseId") ?? "");
  if (!caseId) redirect("/lawyer/matters");
  const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;
  const status = String(formData.get("status") ?? "") as MatterStatus;
  const result = MATTER_STATUSES.includes(status)
    ? await editMatter(caseId, {
        title: String(formData.get("title") ?? ""),
        caseType: String(formData.get("caseType") ?? ""),
        court: String(formData.get("court") ?? ""),
        status,
      })
    : "invalid";
  revalidateMatter(caseId);
  redirect(result === "ok" ? `${path}?edited=1` : `${path}?edit=1&editError=${result}#edit-case`);
}

/** Soft delete or restore (lead lawyer only; the backend enforces it and audits). */
export async function archiveMatterAction(formData: FormData) {
  await requireLawyer();
  const caseId = String(formData.get("caseId") ?? "");
  if (!caseId) redirect("/lawyer/matters");
  const archive = formData.get("archive") === "1";
  const done = await setMatterArchived(caseId, archive);
  revalidateMatter(caseId);
  const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;
  if (!done) redirect(`${path}?archiveError=1`);
  redirect(archive ? "/lawyer/matters?archivedCase=1" : `${path}?restored=1`);
}

export async function addHearingAction(formData: FormData) {
  const session = await getSession();
  if (!session || session.role !== "lawyer") redirect("/lawyer/login");

  const caseId = String(formData.get("caseId") ?? "");
  if (!caseId) redirect("/lawyer/matters");

  const hearing = await addHearing(caseId, {
    date: String(formData.get("date") ?? ""),
    note: String(formData.get("note") ?? ""),
  });

  const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;

  if (!hearing) redirect(`${path}?hearingError=1`);

  revalidateMatter(caseId);
  redirect(path);
}

export async function addHearingNoteAction(formData: FormData) {
  const session = await getSession();
  if (!session || session.role !== "lawyer") redirect("/lawyer/login");

  const caseId = String(formData.get("caseId") ?? "");
  if (!caseId) redirect("/lawyer/matters");

  const hearing = await addHearingNote(
    caseId,
    String(formData.get("hearingId") ?? ""),
    String(formData.get("note") ?? ""),
  );

  const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;

  if (!hearing) redirect(`${path}?noteError=1`);

  revalidatePath(path);
  redirect(path);
}

export async function saveHearingSummaryAction(formData: FormData) {
  const session = await getSession();
  if (!session || session.role !== "lawyer") redirect("/lawyer/login");

  const caseId = String(formData.get("caseId") ?? "");
  const hearingId = String(formData.get("hearingId") ?? "");
  const language = formData.get("language") === "bn" ? "bn" : "en";
  const baseVersion = Number(formData.get("baseVersion"));
  const path = summaryPath(caseId, hearingId);
  const current = await getHearingSummary(caseId, hearingId);

  if (!caseId || !hearingId || !current) {
    redirect(`/lawyer/matters/${encodeURIComponent(caseId)}`);
  }
  // The editor was opened on an older version: never apply it over a newer one.
  if (!Number.isInteger(baseVersion) || baseVersion !== current.version) {
    redirect(`${path}?edit=1&editError=stale#editor`);
  }

  let invalid = false;
  const sections: SummarySection[] = current.sections.map((section) => ({
    ...section,
    claims: section.claims.map((claim) => {
      const prefix = `claim:${section.id}:${claim.id}`;
      const text = String(formData.get(`${prefix}:text`) ?? "").trim();
      const source = String(formData.get(`${prefix}:source`) ?? "").trim();
      const type = String(
        formData.get(`${prefix}:type`) ?? claim.type,
      ) as ClaimType;
      const verification = String(
        formData.get(`${prefix}:verification`) ?? claim.verification,
      ) as Verification;

      if (
        !text ||
        !source ||
        !claimTypes.includes(type) ||
        !verifications.includes(verification)
      ) {
        invalid = true;
      }

      return {
        ...claim,
        type,
        verification,
        text: editLocalized(claim.text, language, text),
        source: editLocalized(claim.source, language, source),
      };
    }),
  }));

  if (invalid) redirect(`${path}?edit=1&editError=invalid#editor`);

  const saved = await saveHearingSummaryVersion(caseId, hearingId, baseVersion, sections);
  if (saved !== "ok") redirect(`${path}?edit=1&editError=${saved}#editor`);

  revalidatePath(path);
  revalidatePath(`/lawyer/matters/${caseId}`);
  revalidatePath("/client/dashboard");
  redirect(`${path}?saved=1#versions`);
}

export async function approveHearingSummaryAction(formData: FormData) {
  const session = await getSession();
  if (!session || session.role !== "lawyer") redirect("/lawyer/login");

  const caseId = String(formData.get("caseId") ?? "");
  const hearingId = String(formData.get("hearingId") ?? "");
  const path = summaryPath(caseId, hearingId);

  if (!caseId || !hearingId || !(await approveHearingSummary(caseId, hearingId))) {
    redirect(`${path}?approveError=1#share`);
  }

  revalidatePath(path);
  revalidatePath(`/lawyer/matters/${caseId}`);
  revalidatePath("/client/dashboard");
  redirect(`${path}?approved=1#share`);
}

/** Upload one file (FormData: caseId, hearingId, file). */
export async function uploadDocumentAction(
  formData: FormData,
): Promise<CaseDocument | null> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return null;

  const caseId = String(formData.get("caseId") ?? "");
  const hearingId = String(formData.get("hearingId") ?? "");
  const file = formData.get("file");
  if (!caseId || !(file instanceof File)) return null;

  const result = await uploadDocument(caseId, hearingId, file);
  if (!result.ok) return null;
  revalidatePath(`/lawyer/matters/${caseId}`);
  return result.document;
}

/** Current processing status of a document (demo documents move to demoStatus). */
export async function refreshDocumentStatusAction(
  caseId: string,
  documentId: string,
  demoStatus: DocumentStatus,
): Promise<DocumentProgress | null> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return null;

  return getDocumentStatus(caseId, documentId, demoStatus);
}

/** Retry only the pages that failed; the rest of the document is not read again. */
export async function retryDocumentPagesAction(
  caseId: string,
  documentId: string,
): Promise<DocumentProgress | null> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return null;

  return retryDocumentPages(caseId, documentId);
}

// ---------- case intelligence (facts, analysis, strategy, hearing updates) ----------

const FACT_CATEGORIES: FactCategory[] = [
  "party",
  "date",
  "place",
  "act_or_omission",
  "document",
  "relief_sought",
  "other",
];
const MAX_DETAIL = 240;

/**
 * Drop every cached render of the matter page (server and client router), so the
 * redirect after a save/confirm shows the new fact version, not the old draft.
 */
function revalidateMatterPage(path: string) {
  revalidatePath(path);
  revalidatePath("/lawyer/matters/[caseId]", "page");
  refresh();
}

/** Back to the matter, on the given tab, with the outcome in the query string. */
function finish(caseId: string, tab: string, result: ActionResult): never {
  const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;
  revalidateMatterPage(path);
  const query = new URLSearchParams({ tab, ai: result.status });
  if (result.status === "error") query.set("detail", result.message.slice(0, MAX_DETAIL));
  if (result.status === "ok" && result.detail) query.set("detail", result.detail.slice(0, MAX_DETAIL));
  redirect(`${path}?${query.toString()}`);
}

function field(formData: FormData, name: string) {
  return String(formData.get(name) ?? "").trim();
}

export async function addFactAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const category = field(formData, "category") as FactCategory;
  const result = FACT_CATEGORIES.includes(category)
    ? await addFact(caseId, { statement: field(formData, "statement"), category })
    : ({ status: "error", message: "category" } as const);
  finish(caseId, "facts", result);
}

/** Stable prefix of the backend's confirm error when the quote is not on the cited page. */
const QUOTE_NOT_FOUND = "QUOTE_NOT_FOUND";

export async function confirmFactAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const factId = field(formData, "factId");
  const result = await confirmFact(caseId, factId);
  if (result.status === "error" && result.message.startsWith(QUOTE_NOT_FOUND)) {
    // A clear message and the Edit fact form for this fact, not a generic failure.
    const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;
    revalidateMatterPage(path);
    const query = new URLSearchParams({ tab: "facts", ai: "quote_not_found", detail: factId });
    redirect(`${path}?${query.toString()}#fact-${encodeURIComponent(factId)}`);
  }
  finish(caseId, "facts", result);
}

/** Share a document with the client or stop sharing it; back to the tab the lawyer was on. */
export async function toggleDocumentShareAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const tab = field(formData, "tab") === "documents" ? "documents" : "hearings";
  const result = await setDocumentShared(caseId, field(formData, "documentId"), formData.get("share") === "1");
  revalidatePath("/client/dashboard");
  finish(caseId, tab, result);
}

export async function editFactAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  finish(
    caseId,
    "facts",
    await editFact(caseId, field(formData, "factId"), {
      statement: field(formData, "statement"),
      documentId: field(formData, "documentId"),
      page: Number(field(formData, "page")),
      quote: field(formData, "quote"),
    }),
  );
}

export async function rejectFactAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const language = await getLanguage();
  const note = field(formData, "note") || dictionaries[language].caseDetail.ai.rejectDefault;
  finish(caseId, "facts", await rejectFact(caseId, field(formData, "factId"), note));
}

/** `detail` of a successful extraction is "created:skipped"; turn it into a readable summary. */
async function withSummary(result: ActionResult, key: "extractedSummary" | "confirmedSummary") {
  if (result.status !== "ok" || !result.detail) return result;
  const copy = dictionaries[await getLanguage()].caseDetail.ai.byDocument;
  if (result.detail === "running") return { status: "ok", detail: copy.extractStarted } as const;
  const [first, second] = result.detail.split(":");
  // "0 confirmed" is not an error: the facts were confirmed before (or need a one-by-one review).
  const text =
    key === "extractedSummary"
      ? format(copy.extractedSummary, { created: first, skipped: second ?? "0" })
      : first === "0"
        ? copy.confirmedNone
        : format(copy.confirmedSummary, { count: first });
  return { status: "ok", detail: text } as const;
}

export async function extractFactsAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const documentId = field(formData, "documentId");
  const result = await extractFacts(caseId, {
    documentId: documentId || undefined,
    replaceDrafts: field(formData, "replaceDrafts") === "1",
  });
  finish(caseId, "facts", await withSummary(result, "extractedSummary"));
}

/** "Cancel extraction": facts found so far stay as drafts. */
export async function cancelExtractionAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  finish(caseId, "facts", await cancelDocumentWork(caseId, field(formData, "documentId")));
}

export async function resumeExtractionAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  finish(caseId, "facts", await resumeDocumentWork(caseId, field(formData, "documentId")));
}

/** Delete a document from the documents list. */
export async function deleteDocumentAction(caseId: string, documentId: string): Promise<ActionResult | null> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return null;
  const result = await deleteDocument(caseId, documentId);
  if (result.status === "ok") revalidatePath(`/lawyer/matters/${encodeURIComponent(caseId)}`);
  return result;
}

/** Cancel / resume the OCR of a document from the documents list (returns the new status). */
export async function cancelDocumentProcessingAction(
  caseId: string,
  documentId: string,
): Promise<ActionResult | null> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return null;
  return cancelDocumentWork(caseId, documentId);
}

export async function resumeDocumentProcessingAction(
  caseId: string,
  documentId: string,
): Promise<ActionResult | null> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return null;
  return resumeDocumentWork(caseId, documentId);
}

export async function confirmVerifiedFactsAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const result = await confirmVerifiedFacts(caseId, field(formData, "documentId"));
  finish(caseId, "facts", await withSummary(result, "confirmedSummary"));
}

export async function runAnalysisAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  finish(caseId, "analysis", await runAnalysis(caseId));
}

export async function runStrategyAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  finish(caseId, "analysis", await runStrategy(caseId));
}

/** Record a hearing outcome; the backend re-runs analysis and strategy. */
export async function submitHearingUpdateAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  const nextDate = field(formData, "nextHearingDate");
  const result = await submitHearingUpdate(caseId, field(formData, "hearingId"), {
    orderText: field(formData, "orderText"),
    notes: field(formData, "notes"),
    nextHearingDate: /^\d{4}-\d{2}-\d{2}$/.test(nextDate) ? nextDate : null,
    nextHearingConfirmed: formData.get("nextHearingConfirmed") === "on",
  });
  revalidateMatter(caseId);
  finish(caseId, "hearings", result);
}

export async function createClientAction(
  _state: CreateClientState,
  formData: FormData,
): Promise<CreateClientState> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return { status: "error", reason: "general" };

  const result = await createClient({
    name: String(formData.get("name") ?? ""),
    phone: String(formData.get("phone") ?? ""),
    email: String(formData.get("email") ?? ""),
    // Passwords are never trimmed.
    password: String(formData.get("password") ?? ""),
    caseId: String(formData.get("caseId") ?? ""),
  });

  if ("error" in result) return { status: "error", reason: result.error };

  revalidatePath("/lawyer/clients");
  revalidatePath("/lawyer/dashboard");

  return { status: "ok", ...result };
}

export async function resetClientPasswordAction(
  _state: ResetPasswordState,
  formData: FormData,
): Promise<ResetPasswordState> {
  const session = await getSession();
  if (!session || session.role !== "lawyer") return { status: "error" };
  const clientId = String(formData.get("clientId") ?? "");
  if (!clientId) return { status: "error" };
  return resetClientPassword(clientId);
}

/** Give an existing client access to this case (case membership, role client). */
export async function linkClientToCaseAction(formData: FormData) {
  await requireLawyer();
  const caseId = field(formData, "caseId");
  if (!caseId) redirect("/lawyer/matters");
  const result = await linkClientToCase(caseId, field(formData, "clientId"));
  const path = `/lawyer/matters/${encodeURIComponent(caseId)}`;
  revalidatePath(path);
  revalidatePath("/lawyer/matters");
  revalidatePath("/lawyer/clients");
  redirect(`${path}?clientLink=${result}#client-access`);
}

/** Profile photo (the rest of the profile is saved by app/profile/actions.ts). */
export async function uploadPhotoAction(formData: FormData) {
  await requireLawyer();
  const file = formData.get("photo");
  const result = file instanceof File && file.size > 0 ? await uploadProfilePhoto(file) : "invalid";
  revalidatePath("/lawyer", "layout");
  revalidatePath("/profile");
  redirect(`/profile?tab=basic&photo=${result}#photo`);
}

export async function removePhotoAction() {
  await requireLawyer();
  const result = await removeProfilePhoto();
  revalidatePath("/lawyer", "layout");
  revalidatePath("/profile");
  redirect(`/profile?tab=basic&photo=${result}#photo`);
}
