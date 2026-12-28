import re
from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

PriorityLevel = Literal["high", "medium", "low"]

_PRIORITY_ORDER: dict[str, int] = {
    "high": 0,
    "medium": 1,
    "low": 2,
}

_GENERIC_CONCEPT_STOPWORDS = {
    "a",
    "an",
    "and",
    "app",
    "application",
    "are",
    "be",
    "channel",
    "channels",
    "delivery",
    "detail",
    "details",
    "feature",
    "features",
    "for",
    "from",
    "how",
    "in",
    "info",
    "information",
    "is",
    "management",
    "method",
    "methods",
    "missing",
    "module",
    "need",
    "needed",
    "of",
    "on",
    "option",
    "options",
    "or",
    "platform",
    "provider",
    "providers",
    "requirement",
    "requirements",
    "service",
    "services",
    "should",
    "site",
    "support",
    "supported",
    "system",
    "systems",
    "the",
    "to",
    "tool",
    "tools",
    "type",
    "types",
    "unspecified",
    "user",
    "users",
    "website",
    "what",
    "which",
    "with",
    "work",
}

_PROJECT_LEVEL_MISSING_CATEGORIES = {
    "deadline",
    "budget",
    "audience",
    "scope",
    "maintenance",
    "acceptance_criteria",
    "roles",
    "content",
}


def _normalize_stem(word: str) -> str:
    if len(word) > 5 and word.endswith("ications"):
        return word[:-1]
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s"):
        return word[:-1]
    return word


def _concept_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in re.findall(r"[a-z0-9]+", text.lower()):
        if raw in _GENERIC_CONCEPT_STOPWORDS or len(raw) <= 2:
            continue
        stem = _normalize_stem(raw)
        if stem not in _GENERIC_CONCEPT_STOPWORDS:
            tokens.add(stem)
    return tokens


def _questions_semantically_overlap(q_a: str, q_b: str) -> bool:
    key_a = _normalize_question_key(q_a)
    key_b = _normalize_question_key(q_b)
    if key_a == key_b:
        return True
    tokens_a = { _normalize_stem(w) for w in key_a.split() if len(w) > 2 } - _GENERIC_CONCEPT_STOPWORDS
    tokens_b = { _normalize_stem(w) for w in key_b.split() if len(w) > 2 } - _GENERIC_CONCEPT_STOPWORDS
    if not tokens_a or not tokens_b:
        return False
    overlap = len(tokens_a & tokens_b)
    if overlap >= 4 and (overlap / min(len(tokens_a), len(tokens_b))) >= 0.75:
        return True
    # Also catch short parent vs specific child questions on the exact same domain concept (e.g. "How should notifications work?" vs "Which notification delivery channels?")
    return overlap >= 1 and min(len(tokens_a), len(tokens_b)) == 1 and overlap == 1

RequirementCategory = Literal[
    "feature",
    "deliverable",
    "deadline",
    "constraint",
    "design",
    "integration",
    "technology",
    "responsibility",
    "other",
]

MissingCategory = Literal[
    "feature",
    "deliverable",
    "deadline",
    "constraint",
    "design",
    "integration",
    "responsibility",
    "budget",
    "scope",
    "audience",
    "content",
    "technology",
    "roles",
    "acceptance_criteria",
    "maintenance",
    "other",
]


def _normalize_key(text: str) -> str:
    return " ".join(text.lower().split())


def _normalize_question_key(text: str) -> str:
    normalized = _normalize_key(text)
    return normalized.rstrip("?.! ")


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


class Evidence(BaseModel):
    quote: str = Field(
        description="Exact text copied verbatim from the original request"
    )


class ClarificationEvidence(BaseModel):
    question_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    answered_at: str = Field(min_length=1)


class UnresolvedDetail(BaseModel):
    id: SkipJsonSchema[str | None] = None
    question_id: SkipJsonSchema[str | None] = None
    detail: str = Field(
        min_length=1,
        description="Specific missing or unclear detail tied to this requirement",
    )
    status: Literal["unclear", "missing"]
    priority: PriorityLevel = "medium"
    clarification_question: str | None = None
    resolved: SkipJsonSchema[bool] = False
    clarification_evidence: SkipJsonSchema[list[ClarificationEvidence]] = Field(
        default_factory=list
    )

    @field_validator("detail")
    @classmethod
    def strip_detail(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Unresolved detail text cannot be empty.")
        return cleaned

    @field_validator("clarification_question")
    @classmethod
    def clean_question(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)


class Requirement(BaseModel):
    id: SkipJsonSchema[str | None] = None
    question_id: SkipJsonSchema[str | None] = None
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: RequirementCategory
    status: Literal["confirmed", "unclear"]
    evidence: list[Evidence] = Field(default_factory=list)
    clarification_evidence: SkipJsonSchema[list[ClarificationEvidence]] = Field(
        default_factory=list
    )
    unresolved_details: list[UnresolvedDetail] = Field(default_factory=list)
    clarification_question: str | None = None
    priority: PriorityLevel = "medium"

    @field_validator("clarification_question")
    @classmethod
    def clean_question(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)

    @model_validator(mode="after")
    def validate_requirement(self):
        if not self.evidence:
            raise ValueError(
                "Confirmed and unclear requirements need evidence."
            )

        deduped_details: list[UnresolvedDetail] = []
        seen_keys: set[str] = set()
        detail_questions: set[str] = set()

        for item in self.unresolved_details:
            key = _normalize_key(item.detail)
            if key in seen_keys:
                continue

            if item.clarification_question:
                q_key = _normalize_question_key(item.clarification_question)
                if q_key in detail_questions:
                    item = item.model_copy(
                        update={"clarification_question": None}
                    )
                else:
                    detail_questions.add(q_key)

            seen_keys.add(key)
            deduped_details.append(item)

        deduped_details.sort(key=lambda d: _PRIORITY_ORDER[d.priority])
        self.unresolved_details = deduped_details

        if self.clarification_question:
            q_key = _normalize_question_key(self.clarification_question)
            if q_key in detail_questions:
                self.clarification_question = None
            elif any(
                d.clarification_question
                and _questions_semantically_overlap(
                    self.clarification_question, d.clarification_question
                )
                for d in deduped_details
            ):
                self.clarification_question = None
            elif self.status == "unclear" and deduped_details:
                parent_q_concepts = _concept_tokens(self.clarification_question)
                if parent_q_concepts and any(
                    parent_q_concepts & _concept_tokens(f"{d.detail} {d.clarification_question or ''}")
                    for d in deduped_details
                    if d.clarification_question
                ):
                    self.clarification_question = None

        # Never leave a clarification question on a confirmed requirement
        # when there are no unresolved details.
        if self.status == "confirmed" and not self.unresolved_details:
            self.clarification_question = None

        return self


class MissingInformation(BaseModel):
    id: SkipJsonSchema[str | None] = None
    question_id: SkipJsonSchema[str | None] = None
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: MissingCategory = "other"
    status: Literal["missing"] = "missing"
    evidence: list[Evidence] = Field(default_factory=list)
    priority: PriorityLevel = "medium"
    clarification_question: str | None = None
    resolved: SkipJsonSchema[bool] = False
    clarification_evidence: SkipJsonSchema[list[ClarificationEvidence]] = Field(
        default_factory=list
    )

    @field_validator("name", "description")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("clarification_question")
    @classmethod
    def clean_question(cls, value: str | None) -> str | None:
        return _clean_optional_text(value)


class ExplicitExclusion(BaseModel):
    item: str = Field(min_length=1)
    description: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)

    @field_validator("item", "description")
    @classmethod
    def strip_exclusion_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Explicit exclusion fields cannot be empty.")
        return cleaned


class RejectedEvidenceRecord(BaseModel):
    requirement_name: str
    quote: str
    reason: str
    requirement_rejected: bool = False


class ProjectAnalysis(BaseModel):
    project_summary: str
    requirements: list[Requirement] = Field(default_factory=list)
    missing_information: list[MissingInformation] = Field(default_factory=list)
    explicit_exclusions: list[ExplicitExclusion] = Field(default_factory=list)
    _rejected_evidence: list[RejectedEvidenceRecord] = PrivateAttr(
        default_factory=list
    )

    @model_validator(mode="after")
    def deduplicate_unresolved_items(self):
        existing_detail_keys: set[str] = set()
        existing_questions: set[str] = set()
        confirmed_requirement_names: set[str] = set()

        for requirement in self.requirements:
            if requirement.status == "confirmed":
                confirmed_requirement_names.add(_normalize_key(requirement.name))
            if requirement.clarification_question:
                q_key = _normalize_question_key(
                    requirement.clarification_question
                )
                if q_key in existing_questions:
                    requirement.clarification_question = None
                else:
                    existing_questions.add(q_key)

            for detail in requirement.unresolved_details:
                existing_detail_keys.add(_normalize_key(detail.detail))
                if detail.clarification_question:
                    q_key = _normalize_question_key(
                        detail.clarification_question
                    )
                    if q_key in existing_questions:
                        detail.clarification_question = None
                    else:
                        existing_questions.add(q_key)

        deduped_missing: list[MissingInformation] = []
        seen_missing_keys: set[str] = set()

        for item in self.missing_information:
            name_key = _normalize_key(item.name)
            question_key = (
                _normalize_question_key(item.clarification_question)
                if item.clarification_question
                else None
            )

            if (
                name_key in existing_detail_keys
                or name_key in seen_missing_keys
                or name_key in confirmed_requirement_names
            ):
                continue
            if question_key and question_key in existing_questions:
                continue

            # Check if this missing item duplicates or is a child detail of an existing requirement
            item_concepts = _concept_tokens(item.name)
            linked_parent: Requirement | None = None
            is_duplicate_of_req_or_detail = False

            if item_concepts and item.category not in _PROJECT_LEVEL_MISSING_CATEGORIES:
                for requirement in self.requirements:
                    req_concepts = _concept_tokens(requirement.name)
                    if not (item_concepts & req_concepts):
                        continue
                    # Check if already covered by an existing detail on that requirement
                    if any(
                        item_concepts & _concept_tokens(d.detail)
                        and (
                            not item.clarification_question
                            or not d.clarification_question
                            or _questions_semantically_overlap(
                                item.clarification_question, d.clarification_question
                            )
                            or _normalize_key(item.name) == _normalize_key(d.detail)
                        )
                        for d in requirement.unresolved_details
                    ):
                        is_duplicate_of_req_or_detail = True
                        break
                    if item.category in {requirement.category, "other"} or requirement.status == "unclear":
                        linked_parent = requirement
                        break

            if is_duplicate_of_req_or_detail:
                continue

            if linked_parent is not None:
                linked_detail = UnresolvedDetail(
                    detail=item.name,
                    status="missing",
                    priority=item.priority,
                    clarification_question=item.clarification_question,
                )
                linked_parent.unresolved_details.append(linked_detail)
                # Re-run validation on the parent requirement so overlapping parent questions collapse cleanly
                validated_parent = Requirement.model_validate(linked_parent.model_dump())
                idx = self.requirements.index(linked_parent)
                self.requirements[idx] = validated_parent
                existing_detail_keys.add(name_key)
                if item.clarification_question:
                    existing_questions.add(_normalize_question_key(item.clarification_question))
                continue

            seen_missing_keys.add(name_key)
            if question_key:
                existing_questions.add(question_key)
            deduped_missing.append(item)

        deduped_missing.sort(key=lambda m: _PRIORITY_ORDER[m.priority])
        self.missing_information = deduped_missing
        return self

    def get_clarification_questions(self) -> list[dict[str, str]]:
        """Return all non-null clarification questions ordered by priority."""
        collected: list[tuple[int, str, str, str]] = []

        for req in self.requirements:
            if req.clarification_question:
                collected.append(
                    (
                        _PRIORITY_ORDER[req.priority],
                        req.priority,
                        req.name,
                        req.clarification_question,
                    )
                )
            for detail in req.unresolved_details:
                if detail.clarification_question:
                    collected.append(
                        (
                            _PRIORITY_ORDER[detail.priority],
                            detail.priority,
                            f"{req.name}: {detail.detail}",
                            detail.clarification_question,
                        )
                    )

        for item in self.missing_information:
            if item.clarification_question:
                collected.append(
                    (
                        _PRIORITY_ORDER[item.priority],
                        item.priority,
                        item.name,
                        item.clarification_question,
                    )
                )

        collected.sort(key=lambda entry: entry[0])
        return [
            {
                "priority": priority,
                "target": target,
                "question": question,
            }
            for _, priority, target, question in collected
        ]


class ProjectObjective(BaseModel):
    objective: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)


class ConfirmedTechnology(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    role: str = "technology"
    confirmation_source: Literal["original_request", "clarification"] = (
        "original_request"
    )
    clarification_question_id: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    clarification_evidence: list[ClarificationEvidence] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_technology_source(self):
        if self.confirmation_source == "original_request" and not self.evidence:
            raise ValueError(
                "Technologies confirmed in the original request require original evidence."
            )
        if self.confirmation_source == "clarification":
            if not self.clarification_evidence:
                raise ValueError(
                    "Technologies confirmed via clarification require clarification evidence."
                )
            if self.evidence:
                raise ValueError(
                    "Clarification-confirmed technologies must not place answers in original evidence."
                )
        return self


class ProjectTimeline(BaseModel):
    delivery_timeframe: str | None = None
    confirmation_source: Literal[
        "original_request", "clarification", "unspecified"
    ] = "unspecified"
    clarification_question_id: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    clarification_evidence: list[ClarificationEvidence] = Field(
        default_factory=list
    )


class ProjectOverview(BaseModel):
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    objectives: list[ProjectObjective] = Field(default_factory=list)
    confirmed_technologies: list[ConfirmedTechnology] = Field(
        default_factory=list
    )


class ConfirmedRequirementItem(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: RequirementCategory
    evidence: list[Evidence] = Field(min_length=1)
    clarification_evidence: list[ClarificationEvidence] = Field(
        default_factory=list
    )
    priority: PriorityLevel


class UnclearRequirementItem(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    original_evidence: list[Evidence] = Field(min_length=1)
    what_remains_unclear: str = Field(min_length=1)
    why_clarification_is_needed: str = Field(min_length=1)
    suggested_question: str | None = None
    priority: PriorityLevel = "medium"
    source_requirement_id: str | None = None
    source_requirement: str | None = None


class MissingInformationItem(BaseModel):
    id: str = Field(min_length=1)
    field_name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: str = "other"
    priority: PriorityLevel = "medium"
    clarification_question: str | None = None
    source_requirement_id: str | None = None
    source_requirement: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


ChecklistSection = Literal[
    "deliverables",
    "functional_requirements",
    "acceptance_criteria",
    "technical_constraints",
    "pending_decisions",
]

_CHECKLIST_SECTION_BY_CATEGORY: dict[str, ChecklistSection] = {
    "deliverable": "deliverables",
    "technology": "technical_constraints",
    "constraint": "technical_constraints",
    "feature": "functional_requirements",
    "integration": "functional_requirements",
    "design": "functional_requirements",
    "deadline": "functional_requirements",
    "responsibility": "functional_requirements",
    "other": "functional_requirements",
}


class ClarificationQuestionItem(BaseModel):
    id: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    question: str = Field(min_length=1)
    priority: PriorityLevel
    priority_label: str = ""
    priority_reason: str = ""
    linked_item_type: Literal[
        "confirmed_requirement", "unclear_requirement", "missing_information"
    ]
    linked_item_id: str = Field(min_length=1)
    linked_item_name: str = Field(min_length=1)
    source_requirement_id: str | None = None
    source_requirement: str | None = None


class QuestionTopicGroup(BaseModel):
    topic: str = Field(min_length=1)
    highest_priority: PriorityLevel
    questions: list[ClarificationQuestionItem] = Field(default_factory=list)


class ChecklistItem(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    requirement_id: str = Field(min_length=1)
    requirement_name: str = Field(min_length=1)
    category: RequirementCategory
    checklist_section: ChecklistSection | None = None
    priority: PriorityLevel
    evidence: list[Evidence] = Field(min_length=1)
    clarification_evidence: list[ClarificationEvidence] = Field(
        default_factory=list
    )
    status: Literal["pending", "completed"] = "pending"
    completed: bool = False

    @model_validator(mode="after")
    def sync_completion_status(self):
        if self.completed and self.status == "pending":
            self.status = "completed"
        elif self.status == "completed" and not self.completed:
            self.completed = True
        if self.checklist_section is None:
            self.checklist_section = _CHECKLIST_SECTION_BY_CATEGORY.get(
                self.category, "functional_requirements"
            )
        return self


class AcceptanceCriterionItem(BaseModel):
    id: str = Field(min_length=1)
    criterion: str = Field(min_length=1)
    requirement_id: str = Field(min_length=1)
    requirement_name: str = Field(min_length=1)
    category: RequirementCategory
    evidence: list[Evidence] = Field(min_length=1)
    confirmation_status: Literal["proposed", "reviewed"] = "proposed"
    is_confirmed_requirement: bool = False


class AssumptionRiskItem(BaseModel):
    id: str = Field(min_length=1)
    kind: Literal["assumption", "risk"] = "risk"
    description: str = Field(min_length=1)
    supporting_source_or_reason: str = Field(min_length=1)
    potential_impact: str = Field(min_length=1)
    recommended_action: str = Field(min_length=1)
    confirmation_status: Literal[
        "unconfirmed", "needs_clarification", "mitigated"
    ] = "needs_clarification"
    linked_item_id: str | None = None
    linked_item_name: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class ScopeInclusionItem(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: RequirementCategory
    evidence: list[Evidence] = Field(min_length=1)
    clarification_evidence: list[ClarificationEvidence] = Field(
        default_factory=list
    )


class PendingScopeItem(BaseModel):
    name: str = Field(min_length=1)
    status: Literal["unclear", "missing"]
    priority: PriorityLevel
    description: str = Field(min_length=1)
    clarification_question: str | None = None
    source_requirement_id: str | None = None
    source_requirement: str | None = None


class ScopeBoundaries(BaseModel):
    confirmed_inclusions: list[ScopeInclusionItem] = Field(
        default_factory=list
    )
    explicit_exclusions: list[ExplicitExclusion] = Field(default_factory=list)
    pending_confirmation: list[PendingScopeItem] = Field(default_factory=list)


ClarificationAnswerStatus = Literal["answered", "needs_follow_up", "unresolved"]


class ClarificationAnswerRecord(BaseModel):
    question_id: str = Field(min_length=1)
    original_question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    status: ClarificationAnswerStatus
    resolved: bool
    linked_item_type: Literal[
        "confirmed_requirement", "unclear_requirement", "missing_information"
    ]
    linked_item_id: str = Field(min_length=1)
    linked_item_name: str = Field(min_length=1)
    source_requirement_id: str | None = None
    source_requirement: str | None = None
    follow_up_question: str | None = None
    reason: str = Field(min_length=1)
    answered_at: str = Field(min_length=1)


class ClarificationAnswerResponse(BaseModel):
    session_id: str = Field(min_length=1)
    question_id: str = Field(min_length=1)
    original_question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    status: ClarificationAnswerStatus
    resolved: bool
    linked_item_type: Literal[
        "confirmed_requirement", "unclear_requirement", "missing_information"
    ]
    linked_item_id: str = Field(min_length=1)
    linked_item_name: str = Field(min_length=1)
    source_requirement_id: str | None = None
    source_requirement: str | None = None
    updated_item_status: str = Field(min_length=1)
    follow_up_question: str | None = None
    duplicate_submission: bool = False
    reason: str = Field(min_length=1)
    answered_at: str = Field(min_length=1)


class ProjectBrief(BaseModel):
    brief_version: str = "1.0"
    session_id: str | None = None
    editable_fields: list[str] = Field(
        default_factory=lambda: [
            "project_overview.summary",
            "confirmed_requirements[].description",
            "clarification_questions[].question",
            "deliverables_checklist[].title",
        ]
    )
    project_overview: ProjectOverview
    project_timeline: ProjectTimeline | None = None
    confirmed_requirements: list[ConfirmedRequirementItem] = Field(
        default_factory=list
    )
    unclear_requirements: list[UnclearRequirementItem] = Field(
        default_factory=list
    )
    missing_information: list[MissingInformationItem] = Field(
        default_factory=list
    )
    clarification_questions: list[ClarificationQuestionItem] = Field(
        default_factory=list
    )
    clarification_questions_by_topic: list[QuestionTopicGroup] = Field(
        default_factory=list
    )
    resolved_clarifications: list[ClarificationAnswerRecord] = Field(
        default_factory=list
    )
    clarification_history: list[ClarificationAnswerRecord] = Field(
        default_factory=list
    )
    deliverables_checklist: list[ChecklistItem] = Field(default_factory=list)
    proposed_acceptance_criteria: list[AcceptanceCriterionItem] = Field(
        default_factory=list
    )
    assumptions_and_risks: list[AssumptionRiskItem] = Field(
        default_factory=list
    )
    scope_boundaries: ScopeBoundaries

    @model_validator(mode="after")
    def validate_brief_integrity(self):
        seen_questions: set[str] = set()
        deduped_questions: list[ClarificationQuestionItem] = []

        for q in self.clarification_questions:
            key = _normalize_question_key(q.question)
            if key in seen_questions:
                continue
            seen_questions.add(key)
            deduped_questions.append(q)

        deduped_questions.sort(key=lambda item: _PRIORITY_ORDER[item.priority])
        self.clarification_questions = deduped_questions

        confirmed_ids = {req.id for req in self.confirmed_requirements}

        for inclusion in self.scope_boundaries.confirmed_inclusions:
            if inclusion.id not in confirmed_ids:
                raise ValueError(
                    f"Confirmed inclusion '{inclusion.name}' references unknown requirement '{inclusion.id}'."
                )

        deduped_checklist: list[ChecklistItem] = []
        seen_checklist_keys: set[str] = set()

        for item in self.deliverables_checklist:
            if item.requirement_id not in confirmed_ids:
                raise ValueError(
                    f"Checklist item '{item.requirement_name}' references unknown requirement '{item.requirement_id}'."
                )
            item_key = _normalize_key(item.requirement_name)
            title_key = _normalize_key(item.title)
            if item_key in seen_checklist_keys or title_key in seen_checklist_keys:
                continue
            seen_checklist_keys.add(item_key)
            seen_checklist_keys.add(title_key)
            deduped_checklist.append(item)

        self.deliverables_checklist = deduped_checklist

        for criterion in self.proposed_acceptance_criteria:
            if criterion.requirement_id not in confirmed_ids:
                raise ValueError(
                    f"Proposed acceptance criterion '{criterion.id}' references unknown or unconfirmed requirement '{criterion.requirement_id}'."
                )
            if (
                criterion.confirmation_status == "proposed"
                and criterion.is_confirmed_requirement
            ):
                raise ValueError(
                    f"Proposed acceptance criterion '{criterion.id}' cannot be marked as a confirmed client requirement."
                )

        unclear_ids = {u.id for u in self.unclear_requirements}
        missing_ids = {m.id for m in self.missing_information}
        valid_req_ids = confirmed_ids | unclear_ids

        for unclear in self.unclear_requirements:
            if unclear.id in confirmed_ids:
                raise ValueError(
                    f"Unclear requirement '{unclear.name}' cannot share confirmed ID '{unclear.id}'."
                )
            if unclear.source_requirement_id is not None:
                if unclear.source_requirement_id == unclear.id:
                    raise ValueError(
                        f"Unclear requirement '{unclear.name}' has a redundant self-referential source_requirement_id."
                    )
                if unclear.source_requirement_id not in valid_req_ids:
                    raise ValueError(
                        f"Unclear requirement '{unclear.name}' references unknown requirement '{unclear.source_requirement_id}'."
                    )

        for pending in self.scope_boundaries.pending_confirmation:
            if (
                pending.source_requirement_id is not None
                and pending.source_requirement_id not in valid_req_ids
            ):
                raise ValueError(
                    f"Pending item '{pending.name}' references unknown requirement '{pending.source_requirement_id}'."
                )

        for missing in self.missing_information:
            if (
                missing.source_requirement_id is not None
                and missing.source_requirement_id not in valid_req_ids
            ):
                raise ValueError(
                    f"Missing item '{missing.field_name}' references unknown requirement '{missing.source_requirement_id}'."
                )

        for question in self.clarification_questions:
            if (
                question.linked_item_type == "confirmed_requirement"
                and question.linked_item_id not in confirmed_ids
            ):
                raise ValueError(
                    f"Clarification question '{question.id}' references unknown confirmed requirement '{question.linked_item_id}'."
                )
            if (
                question.linked_item_type == "unclear_requirement"
                and question.linked_item_id not in unclear_ids
            ):
                raise ValueError(
                    f"Clarification question '{question.id}' references unknown unclear requirement '{question.linked_item_id}'."
                )
            if (
                question.linked_item_type == "missing_information"
                and question.linked_item_id not in missing_ids
            ):
                raise ValueError(
                    f"Clarification question '{question.id}' references unknown missing item '{question.linked_item_id}'."
                )
            if question.source_requirement_id is not None:
                if question.source_requirement_id == question.linked_item_id:
                    raise ValueError(
                        f"Clarification question '{question.id}' has a redundant source_requirement_id matching linked_item_id."
                    )
                if question.source_requirement_id not in valid_req_ids:
                    raise ValueError(
                        f"Clarification question '{question.id}' references unknown requirement '{question.source_requirement_id}'."
                    )

        confirmed_tech_names = {
            r.name
            for r in self.confirmed_requirements
            if r.category == "technology"
        }
        resolved_question_ids = {
            c.question_id
            for c in self.resolved_clarifications
            if c.resolved
        }
        for tech in self.project_overview.confirmed_technologies:
            if tech.confirmation_source == "original_request":
                if tech.name not in confirmed_tech_names:
                    raise ValueError(
                        f"Confirmed technology '{tech.name}' is not backed by a confirmed technology requirement."
                    )
            else:
                if (
                    not tech.clarification_question_id
                    or tech.clarification_question_id not in resolved_question_ids
                ):
                    raise ValueError(
                        f"Clarified technology '{tech.name}' is not backed by a resolved clarification answer."
                    )

        if self.project_timeline is not None:
            tl = self.project_timeline
            if tl.confirmation_source == "original_request":
                if not tl.delivery_timeframe or not tl.evidence:
                    raise ValueError(
                        "Timeline confirmed in original request requires delivery_timeframe and evidence."
                    )
            elif tl.confirmation_source == "clarification":
                if (
                    not tl.delivery_timeframe
                    or not tl.clarification_question_id
                    or tl.clarification_question_id not in resolved_question_ids
                    or not tl.clarification_evidence
                ):
                    raise ValueError(
                        "Timeline confirmed via clarification requires delivery_timeframe, a resolved clarification_question_id, and clarification_evidence."
                    )

        return self
