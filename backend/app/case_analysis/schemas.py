from datetime import date, datetime
from datetime import date as DateValue
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.case_analysis.provenance import FactSelection

Strength = Literal["strong", "moderate", "weak", "insufficient"]
ElementStatus = Literal["met", "missing", "disputed"]


# ------------------------------------------------------------- model output (validated)
SentenceNumbers = list[int]


class QuoteRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID = Field(description="chunk_id of the provision the quote is copied from")
    sentences: SentenceNumbers = Field(max_length=12,
                                       description="Numbers of the provision's [S#] sentences the quote is copied from")


class ElementDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    element: str = Field(min_length=1, max_length=500, description="One legal ingredient, in plain words")
    # Long limits on purpose: Gemini's schema mode drops maxLength, and a long quote is
    # still checked and stored as the exact source span (app.rag.quote_locator).
    element_quote: str = Field(min_length=1, max_length=1500, description="Exact text of the ingredient in the provision")
    element_quote_sentences: SentenceNumbers = Field(
        max_length=12, description="Numbers of the [S#] sentences of the finding's provision the element_quote is from")
    matched_fact_id: UUID | None = Field(description="Confirmed fact that satisfies the ingredient, or null")
    status: ElementStatus


class FindingDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offence_or_claim: str = Field(min_length=1, max_length=300)
    chunk_id: UUID = Field(description="The provision chunk the ingredients come from")
    quote: str = Field(min_length=1, max_length=4000, description="Exact text from that chunk")
    quote_ref: QuoteRef = Field(description="Where the quote is in the provision (a hint; the text is what is checked)")
    elements: list[ElementDraft] = Field(min_length=1, max_length=8)
    strength: Strength
    reasons: list[str] = Field(min_length=1, max_length=6)


class AnalysisDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[FindingDraft] = Field(max_length=8)
    missing_information: list[str] = Field(max_length=10)


# ------------------------------------------------------------- API (master prompt contracts)
class CitationOut(BaseModel):
    chunk_id: UUID
    act_title: str | None
    section: str | None
    language: Literal["bn", "en"] | None
    source_url: str | None
    quote: str | None
    verified: bool = Field(description="Passed the deterministic citation verifier")
    in_force_status: str
    failures: list[str] = Field(description="Why verification failed, if it did")
    warnings: list[str]


class ElementOut(BaseModel):
    element: str
    element_quote: str | None = Field(
        description="Exact span of the cited provision text (located and copied from the database), or null when "
        "the model's quote could not be found in the provision and was dropped")
    matched_fact_id: UUID | None
    status: ElementStatus
    verified: bool = Field(description="element_quote found in the cited provision text")


class ViolationFinding(BaseModel):
    offence_or_claim: str
    section_citation: CitationOut
    elements: list[ElementOut]
    strength: Strength = Field(description="Qualitative only; never a percentage (Rule 4)")
    reasons: list[str]
    statement_type: Literal["ai_inference"] = "ai_inference"
    verification: Literal["verified", "unverified"]


class RetrievedSource(BaseModel):
    chunk_id: UUID
    act_title: str
    section_number: str | None
    language: Literal["bn", "en"]
    source_url: str
    best_score: float = Field(description="Reranker score, or cosine similarity with the mock reranker")
    from_fact_ids: list[UUID]


class PrecedentOut(BaseModel):
    """A related Supreme Court judgment (precedents pilot; lawyer only, never the client dashboard)."""

    judgment_id: UUID
    case_number: str
    division: Literal["AD", "HCD"] = Field(description="AD = Appellate Division, HCD = High Court Division")
    judgment_date: str = Field(description="ISO date, or 'Date not stated in judgment' (never guessed)")
    bench: list[str]
    parties: str = Field(description="As published; family-case parties shown as initials")
    areas: list[str]
    segment_id: UUID
    quote_kind: Literal["held", "ratio"]
    quote: str = Field(description="Short held/ratio quote, verbatim from the judgment (redacted where required)")
    source_url: str = Field(description="The Supreme Court's PDF of the judgment")
    status_note: str = Field(description="Always shown: precedent status is not verified (may be overruled)")
    score: float
    similarity: float
    verified: bool = Field(description="Quote re-checked against the approved precedents DB at analysis time")
    statement_type: Literal["retrieved_source"] = "retrieved_source"


class HearingRef(BaseModel):
    id: UUID
    number: int = Field(description="Hearing number in the case, in hearing order (1 = first)")
    date: DateValue | None = Field(description="Scheduled date of the hearing, if known")


class DocumentRef(BaseModel):
    id: UUID
    name: str


class Provenance(BaseModel):
    """What this version was built from, and whether the case has moved on since."""

    hearing: HearingRef | None = Field(description="Latest hearing taken into account; null before any hearing update")
    fact_count: int = Field(description="Confirmed facts this version used")
    facts_hash: str = Field(description="SHA-256 of the sorted fact ids used")
    documents: list[DocumentRef] = Field(description="Documents those facts were extracted from")
    provider: str = Field(description="Provider that answered, or 'none' when no model call was needed")
    model: str | None = Field(description="Model that answered, null for legacy rows and no-call abstentions")
    selection: FactSelection | None = Field(description="The lawyer's document/hearing filter; null = all confirmed facts")
    outdated: bool = Field(description="Facts, documents or hearings changed since this version")
    outdated_reasons: list[Literal["facts_changed", "documents_changed", "hearing_changed", "analysis_newer"]]
    legacy_mock: bool = Field(description="Old mock output (origin ai_mock): re-run to replace it; kept as history")


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selection: FactSelection | None = Field(
        default=None, description="Analyse only facts from these documents/hearings; omit for all confirmed facts")
    incident_date: date | None = Field(default=None, description="Statutes not in force on this date are excluded")
    language: Literal["bn", "en"] | None = Field(default=None, description="Restrict statute language; omit for both")


class AnalysisOut(BaseModel):
    id: UUID
    case_id: UUID
    version: int
    supersedes_id: UUID | None
    trigger: Literal["manual", "hearing_update"]
    status: Literal["succeeded", "insufficient_information", "failed"]
    fact_set_hash: str
    fact_ids: list[UUID]
    incident_date: date | None
    provider: str
    origin: Literal["ai", "ai_mock"]
    findings: list[ViolationFinding]
    missing_information: list[str]
    retrieved_sources: list[RetrievedSource]
    abstain_reason: str | None
    precedent_note: str
    verification_summary: dict
    warnings: list[str]
    precedents: list[PrecedentOut] = Field(default_factory=list, description=(
        "Related approved judgments (PRECEDENTS_ENABLED only). Retrieved, not AI conclusions; status not verified."))
    precedents_searched: bool = Field(default=False, description=(
        "Precedent search ran for this version; with an empty list the UI says 'No precedent in knowledge base'"))
    provenance: Provenance
    review_status: Literal["draft"] = Field(default="draft", description="AI output is a draft (Rule 5)")
    created_by: UUID
    created_at: datetime
    unchanged: bool = Field(default=False, description=(
        "True when nothing changed since this (latest) version: same confirmed facts, same retrieved "
        "provisions, same selection. No model was called and no new version was made."))
    mode: Literal["full", "delta"] = Field(default="full", description=(
        "delta: a hearing reassessment that sent the model only the changed facts and a summary of the "
        "previous findings"))


class AnalysisVersionSummary(BaseModel):
    id: UUID
    version: int
    status: str
    fact_set_hash: str
    provider: str
    model: str | None
    origin: str
    findings: int
    hearing_number: int | None
    outdated: bool
    created_at: datetime


class FindingChangeOut(BaseModel):
    offence_or_claim: str
    before: Strength | None = Field(description="Strength in the earlier version; null = added")
    after: Strength | None = Field(description="Strength in the later version; null = removed")


class AnalysisComparison(BaseModel):
    base_version: int
    target_version: int
    added: list[str] = Field(description="Findings only in the later version")
    removed: list[str] = Field(description="Findings only in the earlier version")
    changed: list[FindingChangeOut] = Field(description="Findings in both whose strength changed")
    missing_added: list[str]
    missing_removed: list[str]
