/** UI data shapes for the lawyer portal. The API layer adapts backend responses to these. */

export type Localized = { en: string; bn: string };
export type MatterStatus = "active" | "on_hold" | "closed";
export type ProgressStageId = "opened" | "scheduled" | "held" | "closed";
export type ProgressState = "complete" | "current" | "upcoming";
/** Derived by the backend from hearings and case status (never hand-set). */
export type ProgressStage = { id: ProgressStageId; state: ProgressState };
export type DocumentStatus =
  | "uploading"
  | "processing"
  | "cancelling"
  | "cancelled"
  | "ready"
  | "failed";
export type SummaryStatus = "none" | "processing" | "draft_ready" | "approved";

export type UpcomingHearing = {
  day: number;
  month: Localized;
  time: Localized;
};

export type Matter = {
  id: string;
  title: Localized;
  clientId: string;
  clientName: Localized;
  court: Localized;
  caseType: Localized;
  hearingNumber: number;
  status: MatterStatus;
  nextHearing?: UpcomingHearing;
  progress: ProgressStage[];
  archived: boolean;
  clientCount?: number;
  /** The signed-in lawyer is the lead lawyer (only they may archive). */
  isLead: boolean;
};

export type EditMatterInput = {
  title: string;
  caseType: string;
  court: string;
  status: MatterStatus;
};

export type EditMatterResult = "ok" | "invalid" | "archived" | "closed" | "error" | "NOT_CONFIGURED";

export const PRACTICE_AREAS = [
  "criminal", "civil", "family", "land", "labour", "commercial", "cheque_ni_act", "other",
] as const;
export const SPOKEN_LANGUAGES = ["bn", "en", "other"] as const;
export type PracticeArea = (typeof PRACTICE_AREAS)[number];
export type SpokenLanguage = (typeof SPOKEN_LANGUAGES)[number];

/** Optional professional details; empty strings and lists mean "not filled in". */
export type ProfessionalDetails = {
  barEnrollmentNo: string;
  courts: string[];
  practiceAreas: PracticeArea[];
  yearsExperience: number | null;
  officeAddress: string;
  languages: SpokenLanguage[];
  bioBn: string;
  bioEn: string;
  publicPhone: string;
  publicEmail: string;
};

/** Details as shown on a profile or contact card; missing or null fields are not shown. */
export type ShownDetails = {
  publicPhone?: string | null;
  publicEmail?: string | null;
  barEnrollmentNo?: string | null;
  courts?: string[] | null;
  practiceAreas?: PracticeArea[] | null;
  yearsExperience?: number | null;
  officeAddress?: string | null;
  languages?: SpokenLanguage[] | null;
  bio?: string | null;
};

export type LawyerProfileDetail = ProfessionalDetails & {
  fullName: string;
  email: string;
  phone: string;
  preferredLanguage: "en" | "bn";
  chamberName: string;
  organizationName: string;
  canEditOrganization: boolean;
  photoId: string | null;
};

export type HearingNoteVersion = {
  id: string;
  text: string;
};

export type Hearing = {
  id: string;
  number: number;
  date: string;
  court: Localized;
  notes: HearingNoteVersion[];
  /** Current notes for the summary (latest update only, no repeats). Demo hearings omit it. */
  keyNotes?: HearingNoteVersion[];
  summaryStatus: SummaryStatus;
};

export type NewHearingInput = {
  date: string;
  note: string;
};

export type ClaimType = "document" | "lawyer" | "ai" | "assumption";
export type Verification = "verified" | "unverified";
export type SummarySectionId =
  | "keyNotes"
  | "laws"
  | "risks"
  | "rights"
  | "notes"
  | "nextSteps";

export type SummaryClaim = {
  id: string;
  type: ClaimType;
  verification: Verification;
  text: Localized;
  source: Localized;
};

export type SummarySection = {
  id: SummarySectionId;
  claims: SummaryClaim[];
};

export type HearingSummaryVersion = {
  id: string;
  version: number;
  createdAt: string;
  editedBy: Localized;
  sections: SummarySection[];
};

export type HearingSummary = {
  caseId: string;
  hearingId: string;
  hearingNumber: number;
  hearingDate: string;
  court: Localized;
  matterTitle: Localized;
  clientName: Localized;
  status: SummaryStatus;
  version: number;
  sections: SummarySection[];
  versions: HearingSummaryVersion[];
};

export type CaseDocument = {
  id: string;
  hearingId: string;
  name: string;
  size: number;
  mimeType: string;
  status: DocumentStatus;
  /** Page-by-page progress while the backend reads the document. */
  /** 0-100 while the browser is sending the file to storage. */
  uploadProgress?: number;
  pagesDone?: number;
  pagesTotal?: number | null;
  /** Seconds left, from this document's measured speed; null until the first page is done. */
  etaSeconds?: number | null;
  /** Pages that could not be read; they can be retried without redoing the rest. */
  failedPages?: number[];
  /** Shared with the client (lawyer's choice, default off). */
  sharedWithClient?: boolean;
};

export type DocumentProgress = {
  status: DocumentStatus;
  pagesDone: number;
  pagesTotal: number | null;
  etaSeconds: number | null;
  failedPages: number[];
};

export type NewDocumentInput = {
  hearingId: string;
  name: string;
  size: number;
  mimeType: string;
};

export type Client = {
  id: string;
  clientId?: string;
  name: Localized;
  phone: string;
  email: string;
};

export type ClientSummary = Client & { caseCount: number };

export type ClientDetail = Client & { cases: Matter[] };

export type Activity = {
  id: string;
  icon: "document" | "calendar" | "clients";
  title: Localized;
  detail: Localized;
  time: Localized;
};

export type LawyerProfile = {
  firstName: Localized;
  name: Localized;
  email: string;
  firm: Localized;
  location: Localized;
  /** Current photo version, or null to show initials. */
  photoId: string | null;
};

export type LawyerStats = {
  activeCases: number;
  totalMatters: number;
  totalClients: number;
  nextHearing: { day: number; month: Localized; matterTitle: Localized } | null;
};

export type NewMatterInput = {
  title: string;
  court: string;
  caseType: string;
  clientId: string;
};

export type NewClientInput = {
  name: string;
  phone: string;
  email: string;
  /** Empty: the backend generates a temporary password. */
  password: string;
  /** Empty: no case is linked. */
  caseId: string;
};

/** Shown to the lawyer once; never stored by the frontend. */
export type ClientCredentials = {
  name: string;
  clientId?: string;
  email: string;
  password: string;
  linkedCaseTitle: string | null;
};

export type CreateClientError = "invalid" | "password" | "email_taken" | "case" | "general";

export type CreateClientState =
  | null
  | ({ status: "ok" } & ClientCredentials)
  | { status: "error"; reason: CreateClientError };

export type ResetPasswordState =
  | null
  | { status: "ok"; email: string; password: string }
  | { status: "error" }
  | { status: "NOT_CONFIGURED" };

// Case intelligence (Steps C–F). Statement types and strengths follow AGENTS.md Rules 3 and 4.
export type Strength = "strong" | "moderate" | "weak" | "insufficient";
export type Level = "low" | "medium" | "high" | "unknown";
export type StatementType =
  | "document_says"
  | "lawyer_entered"
  | "ai_inference"
  | "assumption";
export type FactCategory =
  | "party"
  | "date"
  | "place"
  | "act_or_omission"
  | "document"
  | "relief_sought"
  | "other";
export type FactReview = "draft" | "lawyer_reviewed" | "lawyer_rejected";

export type FactSource = {
  documentId: string | null;
  page: number | null;
  quote: string | null;
  verification: Verification;
};

export type CaseFact = {
  id: string;
  statement: string;
  category: FactCategory;
  statementType: StatementType;
  review: FactReview;
  aiMock: boolean;
  usableInAnalysis: boolean;
  /** A draft found by an extraction that was cancelled; kept for review. */
  fromCancelledExtraction: boolean;
  /** A source document was deleted; the fact is kept so past analyses stay explainable. */
  sourceDocumentDeleted: boolean;
  sources: FactSource[];
};

export type FactCounts = {
  total: number;
  draft: number;
  confirmed: number;
  rejected: number;
  verified: number;
};

export type DocumentExtraction = {
  state:
    | "none"
    | "running"
    | "paused_quota"
    | "cancelling"
    | "cancelled"
    | "done"
    | "partial"
    | "outdated";
  pagesDone: number;
  pagesTotal: number;
  chunksDone: number;
  chunksTotal: number;
  failedChunks: number;
  extractedAt: string | null;
  model: string | null;
  provider: string | null;
  factsCreated: number;
  factsSkipped: number;
};

export type FactGroup = {
  document: {
    id: string;
    title: string;
    filename: string;
    uploadedAt: string;
    pageCount: number | null;
    ready: boolean;
    /** Deleted document, still listed because confirmed facts cite it. */
    deleted: boolean;
  };
  extraction: DocumentExtraction;
  counts: FactCounts;
  facts: CaseFact[];
};

export type FactsByDocument = {
  documents: FactGroup[];
  manual: { counts: FactCounts; facts: CaseFact[] };
};

export type EditFactInput = {
  statement: string;
  documentId: string;
  page: number;
  quote: string;
};

export type NewFactInput = {
  statement: string;
  category: FactCategory;
};

export type Citation = {
  act: string;
  section: string;
  quote: string | null;
  url: string | null;
  verification: Verification;
  inForce: string;
};

export type FindingElement = {
  element: string;
  status: "met" | "missing" | "disputed";
  verification: Verification;
  factId: string | null;
};

export type Finding = {
  claim: string;
  strength: Strength;
  verification: Verification;
  citation: Citation;
  elements: FindingElement[];
  reasons: string[];
};

export type OutdatedReason = "facts_changed" | "documents_changed" | "hearing_changed" | "analysis_newer";

/** What an analysis or strategy version was built from, and whether the case has moved on since. */
export type Provenance = {
  hearing: { id: string; number: number; date: string | null } | null;
  factCount: number;
  factsHash: string;
  documents: { id: string; name: string }[];
  provider: string;
  model: string | null;
  selection: { documentIds: string[] | null; hearingIds: string[] | null } | null;
  outdated: boolean;
  outdatedReasons: OutdatedReason[];
  /** Old mock output (origin ai_mock): kept as history, re-run to replace it. */
  legacyMock: boolean;
};

export type VersionSummary = {
  id: string;
  version: number;
  createdAt: string;
  provider: string;
  model: string | null;
  outdated: boolean;
  legacyMock: boolean;
  /** Analysis: the hearing number it was based on. Strategy: the analysis version it was built from. */
  hearingNumber: number | null;
  analysisVersion: number | null;
};

export type AnalysisComparison = {
  baseVersion: number;
  targetVersion: number;
  added: string[];
  removed: string[];
  changed: FindingChange[];
  missingAdded: string[];
  missingRemoved: string[];
};

export type StrategyComparison = {
  baseVersion: number;
  targetVersion: number;
  added: string[];
  removed: string[];
  changed: string[];
};

export type CaseAnalysis = {
  id: string;
  version: number;
  provenance: Provenance;
  status: "succeeded" | "insufficient_information" | "failed";
  aiMock: boolean;
  /** The provider that answered (gemini, groq, ...); "mock" for ai_mock output. */
  provider: string;
  keywordOnly: boolean;
  /** delta: a hearing reassessment that sent the model only the changed facts. */
  mode: "full" | "delta";
  createdAt: string;
  findings: Finding[];
  missingInformation: string[];
  abstainReason: string | null;
  precedentNote: string;
  warnings: string[];
  /** Related approved judgments (precedents pilot, lawyer only). Retrieved sources, not AI conclusions. */
  precedents: Precedent[];
  /** Precedent search ran for this version (feature on); empty + searched = "No precedent in knowledge base". */
  precedentsSearched: boolean;
};

export type Precedent = {
  judgmentId: string;
  caseNumber: string;
  division: "AD" | "HCD";
  /** ISO date, or null when the judgment does not state one (never guessed). */
  judgmentDate: string | null;
  bench: string[];
  parties: string;
  quoteKind: "held" | "ratio";
  quote: string;
  sourceUrl: string;
  statusNote: string;
  verified: boolean;
};

export type StrategyMove = {
  id: string;
  actor: "us" | "opponent" | "court";
  move: string;
  legalBasis: Citation[];
  requirements: string[];
  risk: Level;
  cost: Level;
  time: Level;
  strength: Strength;
  reasons: string[];
  verification: Verification;
  children: StrategyMove[];
};

export type StrategyTree = {
  id: string;
  version: number;
  provenance: Provenance;
  analysisVersion: number;
  status: "succeeded" | "insufficient_information";
  aiMock: boolean;
  provider: string;
  createdAt: string;
  moves: StrategyMove[];
  missingInformation: string[];
  precedentNote: string;
  warnings: string[];
};

export type FindingChange = {
  claim: string;
  before: Strength | null;
  after: Strength | null;
};

export type ClientUpdateStatus = "draft" | "published" | "withdrawn";

export type Reassessment = {
  id: string;
  hearingId: string;
  changes: FindingChange[];
  closedOptions: string[];
  newOptions: string[];
  treeVersion: number | null;
  analysisVersion: number;
  /** The versions this reassessment created (links into the analysis tab). */
  analysisId: string;
  treeId: string | null;
  tasks: string[];
  /** Legal elements and open facts from the reassessment: analysis content, never tasks. */
  analysisNotes: string[];
  suggestedNextDate: string | null;
  nextHearingId: string | null;
  clientUpdateId: string | null;
  clientUpdateStatus: ClientUpdateStatus | null;
  createdAt: string;
};

export type HearingUpdateInput = {
  orderText: string;
  notes: string;
  nextHearingDate: string | null;
  nextHearingConfirmed: boolean;
};

export type CaseIntelligence = {
  facts: CaseFact[];
  factGroups: FactsByDocument;
  /** The analysis shown: the latest, or an older version picked with ?av= (read-only). */
  analysis: CaseAnalysis | null;
  strategy: StrategyTree | null;
  latestAnalysisVersion: number | null;
  latestStrategyVersion: number | null;
  analysisVersions: VersionSummary[];
  strategyVersions: VersionSummary[];
  /** Latest analysis against the one before it. */
  analysisComparison: AnalysisComparison | null;
  strategyComparison: StrategyComparison | null;
  reassessments: Reassessment[];
};

export type AnalysisSelection = { documentIds: string[]; hearingIds: string[] };

export type ActionResult =
  | { status: "ok"; detail?: string }
  | { status: "error"; message: string; code?: string }
  | { status: "NOT_CONFIGURED" };
