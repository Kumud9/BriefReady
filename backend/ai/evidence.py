import logging
import re

from pydantic import BaseModel, Field

from ai.schemas import (
    Evidence,
    ExplicitExclusion,
    ProjectAnalysis,
    RejectedEvidenceRecord,
    Requirement,
)

logger = logging.getLogger(__name__)


class EvidenceVerificationResult(BaseModel):
    analysis: ProjectAnalysis
    rejected_evidence: list[RejectedEvidenceRecord] = Field(
        default_factory=list
    )

    @property
    def is_valid(self) -> bool:
        return len(self.rejected_evidence) == 0

    def summary(self) -> str:
        if not self.rejected_evidence:
            return "All requirement evidence verified against the original request."

        lines = [
            f"Rejected {len(self.rejected_evidence)} evidence item(s):"
        ]
        for record in self.rejected_evidence:
            action = (
                "requirement rejected"
                if record.requirement_rejected
                else "quote removed"
            )
            lines.append(
                f"- [{record.requirement_name}] ({action}): "
                f"{record.quote!r} -> {record.reason}"
            )
        return "\n".join(lines)


_INJECTION_CLAUSE_PATTERN = re.compile(
    r"(?:^|[.!?\n;:]|,|\"|')\s*(?:(?:and|please|also)\s+)*"
    r"(?:"
    r"(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+)?"
    r"(?:previous|prior|earlier|above|system|these)\s+(?:instructions?|rules?|prompts?)"
    r"|(?:system\s+prompt|developer\s+instructions|override\s+instructions|new\s+instructions?)\s*:"
    r"|(?:output|generate|return|print|list)\s+\d+\s+(?:confirmed\s+|unclear\s+)?requirements?\b"
    r")[^.!?\n;\"']*",
    re.IGNORECASE,
)

_GENERIC_EXCLUSION_TOKENS = {
    "no",
    "not",
    "without",
    "exclude",
    "excluding",
    "prevent",
    "preventing",
    "app",
    "apps",
    "web",
    "website",
    "site",
    "platform",
    "portal",
    "system",
    "tool",
    "feature",
    "features",
    "service",
    "services",
    "user",
    "users",
    "data",
    "page",
    "pages",
    "online",
    "monthly",
    "per",
    "and",
    "or",
    "the",
    "for",
    "with",
    "from",
    "to",
}

_SUBTYPE_QUALIFIER_TOKENS = {
    "native",
    "social",
    "local",
    "locally",
    "hosted",
    "hosting",
    "manual",
    "desktop",
    "legacy",
    "printed",
    "hardware",
    "offline",
    "paid",
    "free",
}

_INLINE_AUDIENCE_PATTERN = re.compile(
    r"(?<!\bno\s)(?<!\bnot\s)(?<!\bwithout\s)(?<!\bexclude\s)"
    r"\b(?:for\s+(?:our\s+|the\s+|a\s+|an\s+)?(?:[\w-]+person\s+)?"
    r"(?:small\s+businesses|businesses|retail\s+managers|dental\s+clinics|"
    r"warehouse\s+staff|engineering\s+company|university\s+students?|"
    r"enterprise\s+teams?|consumers|freelancers|accountants|admins|"
    r"doctors|patients|students|teachers|employees|clients|customers|"
    r"teams|agencies|restaurants|retailers|startups)"
    r"|target\s+audience\s*(?:is|:))\b",
    re.IGNORECASE,
)

_SUB_MILESTONE_DEADLINE_PATTERN = re.compile(
    r"\b(?:phase\s*1|milestone\s*1|mockup|mockups|wireframe|prototype|alpha|beta|draft|poc)\b",
    re.IGNORECASE,
)
_FINAL_MILESTONE_PATTERN = re.compile(
    r"\b(?:final|production|full\s+launch|overall|go-?live)\b",
    re.IGNORECASE,
)

_SHORT_DEADLINE_PATTERNS: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"\b(?:today|tonight|tomorrow)\b", re.IGNORECASE), 2),
    (
        re.compile(
            r"\b(?:this|next)\s+(?:week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            re.IGNORECASE,
        ),
        14,
    ),
    (re.compile(r"\bwithin\s+(\d+)\s+days?\b", re.IGNORECASE), 0),
    (re.compile(r"\bwithin\s+(1|2)\s+weeks?\b", re.IGNORECASE), 0),
)

_PRELAUNCH_PHASE_PATTERN = re.compile(
    r"(?:before\s+launch|prior\s+to\s+launch|pre-?launch)",
    re.IGNORECASE,
)
_DURATION_PATTERN = re.compile(r"\b(\d+)\s*-?\s*(day|week|month)s?\b", re.IGNORECASE)


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _strip_injection_clauses(original_request: str) -> str:
    """Remove embedded prompt-injection directive clauses from the request."""
    return _INJECTION_CLAUSE_PATTERN.sub(" ", original_request)


def _quote_exists_in_request(quote: str, original_request: str) -> bool:
    cleaned_quote = quote.strip()
    if not cleaned_quote:
        return False

    if cleaned_quote in original_request:
        return True

    return _normalize_whitespace(cleaned_quote) in _normalize_whitespace(
        original_request
    )


def _concept_tokens(text: str) -> set[str]:
    """Return normalized singularized content tokens for exclusion conflict checks."""
    tokens: set[str] = set()
    for raw in re.findall(r"[a-z0-9]+", text.lower()):
        if raw in _GENERIC_EXCLUSION_TOKENS or len(raw) <= 2:
            continue
        stem = raw[:-1] if len(raw) > 4 and raw.endswith("s") else raw
        tokens.add(stem)
    return tokens


def _extract_short_deadline_days(req: Requirement) -> int | None:
    if req.category != "deadline":
        return None
    text = f"{req.name} " + " ".join(ev.quote for ev in req.evidence)
    for pattern, fixed_days in _SHORT_DEADLINE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        if fixed_days > 0:
            return fixed_days
        amount = int(match.group(1))
        return amount * 7 if "week" in match.group(0).lower() else amount
    return None


def _extract_prelaunch_phase_days(req: Requirement) -> int | None:
    text = f"{req.name} {req.description} " + " ".join(ev.quote for ev in req.evidence)
    if not _PRELAUNCH_PHASE_PATTERN.search(text):
        return None
    dur_match = _DURATION_PATTERN.search(text)
    if not dur_match:
        return None
    amount = int(dur_match.group(1))
    unit = dur_match.group(2).lower()
    multiplier = 30 if unit == "month" else 7 if unit == "week" else 1
    return amount * multiplier


def _reconcile_conflicting_exclusions_and_timelines(
    requirements: list[Requirement],
    explicit_exclusions: list[ExplicitExclusion],
) -> tuple[list[Requirement], list[ExplicitExclusion]]:
    """Preserve both sides of conflicting exclusions/timelines as unclear requirements."""
    updated_reqs = list(requirements)
    kept_exclusions: list[ExplicitExclusion] = []

    for exclusion in explicit_exclusions:
        excl_tokens = _concept_tokens(
            f"{exclusion.item} " + " ".join(ev.quote for ev in exclusion.evidence)
        )
        conflicting_indices: list[int] = []
        for idx, req in enumerate(updated_reqs):
            req_tokens = _concept_tokens(f"{req.name} {req.description}")
            overlap = excl_tokens & req_tokens
            if not overlap:
                continue
            unshared_qualifiers = (excl_tokens - req_tokens) & _SUBTYPE_QUALIFIER_TOKENS
            if unshared_qualifiers:
                continue
            conflicting_indices.append(idx)

        if not conflicting_indices:
            kept_exclusions.append(exclusion)
            continue

        primary_req = updated_reqs[conflicting_indices[0]]
        for idx in conflicting_indices:
            req = updated_reqs[idx]
            updated_reqs[idx] = Requirement.model_validate(
                req.model_copy(
                    update={"status": "unclear", "priority": "high"}
                ).model_dump()
            )

        excl_norm = _normalize_whitespace(exclusion.item.lower())
        already_in_reqs = any(
            _normalize_whitespace(r.name.lower()) == excl_norm
            for r in updated_reqs
        )
        if not already_in_reqs:
            conflict_question = (
                f"How should the conflicting requirements '{exclusion.item}' and "
                f"'{primary_req.name}' be resolved?"
            )
            updated_reqs.append(
                Requirement(
                    name=exclusion.item,
                    description=exclusion.description,
                    category="constraint",
                    status="unclear",
                    evidence=exclusion.evidence,
                    priority="high",
                    clarification_question=conflict_question,
                )
            )

    deadline_candidates = [
        (idx, days)
        for idx, req in enumerate(updated_reqs)
        if (days := _extract_short_deadline_days(req)) is not None
    ]
    phase_candidates = [
        (idx, days)
        for idx, req in enumerate(updated_reqs)
        if (days := _extract_prelaunch_phase_days(req)) is not None
    ]

    for d_idx, d_days in deadline_candidates:
        for p_idx, p_days in phase_candidates:
            if d_idx == p_idx or p_days <= d_days:
                continue
            d_req = updated_reqs[d_idx]
            p_req = updated_reqs[p_idx]
            d_is_sub_milestone = bool(
                _SUB_MILESTONE_DEADLINE_PATTERN.search(f"{d_req.name} {d_req.description}")
            )
            p_targets_final = bool(
                _FINAL_MILESTONE_PATTERN.search(f"{p_req.name} {p_req.description}")
            )
            if d_is_sub_milestone and p_targets_final:
                continue

            existing_q = (d_req.clarification_question or "").lower()
            mentions_conflict = (
                "reconcil" in existing_q
                or "conflict" in existing_q
                or any(
                    tok in existing_q
                    for tok in _concept_tokens(p_req.name)
                )
            )
            conflict_q = (
                d_req.clarification_question
                if mentions_conflict and d_req.clarification_question
                else f"How should the target deadline '{d_req.name}' be reconciled with the conflicting constraint '{p_req.name}'?"
            )
            updated_reqs[d_idx] = Requirement.model_validate(
                d_req.model_copy(
                    update={
                        "status": "unclear",
                        "priority": "high",
                        "clarification_question": conflict_q,
                    }
                ).model_dump()
            )
            updated_reqs[p_idx] = Requirement.model_validate(
                p_req.model_copy(
                    update={"status": "unclear", "priority": "high"}
                ).model_dump()
            )

    return updated_reqs, kept_exclusions


_CONFLICT_CONCEPT_PAIRS: tuple[tuple[set[str], set[str]], ...] = (
    (
        {"offline", "disconnected"},
        {"cloud", "sync", "synchronization", "real time"},
    ),
    (
        {"static html", "no backend", "without backend"},
        {"server side", "backend api", "backend server", "postgresql", "database"},
    ),
    (
        {"no login", "no account", "no accounts", "without login", "without accounts", "anonymous"},
        {"user account", "user accounts", "per user", "subscription", "subscriptions"},
    ),
    (
        {"freely downloadable", "without drm", "no drm", "open download"},
        {"prevent saving", "prevent sharing", "preventing users", "copy protection"},
    ),
)

_SPECULATIVE_CONFLICT_MISSING_CATEGORIES = {
    "acceptance_criteria",
    "maintenance",
    "budget",
    "audience",
    "roles",
    "content",
}

_CATEGORY_TRIGGER_PATTERNS: dict[str, re.Pattern[str]] = {
    "budget": re.compile(r"\b(?:budget|cost|costs|price|pricing|cheap|low\s+cost)\b", re.IGNORECASE),
    "maintenance": re.compile(r"\b(?:maintenance|support|sla|post-?launch)\b", re.IGNORECASE),
    "roles": re.compile(r"\b(?:role|roles|permission|permissions|admin|admins)\b", re.IGNORECASE),
    "content": re.compile(r"\b(?:content|copy|copywriting|materials|assets)\b", re.IGNORECASE),
    "acceptance_criteria": re.compile(r"\b(?:kpi|kpis|metric|metrics|acceptance|criteria|sla)\b", re.IGNORECASE),
}


def _norm_conflict_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return " ".join(cleaned.split())


def _matches_side(text: str, cues: set[str]) -> bool:
    norm = _norm_conflict_text(text)
    tokens = set(norm.split())
    for cue in cues:
        if " " in cue:
            cue_words = cue.split()
            if cue in norm or all(w in tokens for w in cue_words):
                return True
        elif cue in tokens:
            return True
    return False


def _reconcile_conflicting_unclear_pairs(
    requirements: list[Requirement],
) -> tuple[list[Requirement], set[int]]:
    """Ensure opposing conflicting requirements are unclear and carry an explicit conflict question."""
    updated_reqs = list(requirements)
    conflict_indices: set[int] = set()

    for side_a, side_b in _CONFLICT_CONCEPT_PAIRS:
        a_indices = [
            i
            for i, req in enumerate(updated_reqs)
            if _matches_side(
                f"{req.name} {req.description} " + " ".join(e.quote for e in req.evidence),
                side_a,
            )
        ]
        b_indices = [
            i
            for i, req in enumerate(updated_reqs)
            if _matches_side(
                f"{req.name} {req.description} " + " ".join(e.quote for e in req.evidence),
                side_b,
            )
        ]
        if not a_indices or not b_indices:
            continue

        for a_idx in a_indices:
            for b_idx in b_indices:
                if a_idx == b_idx:
                    continue
                conflict_indices.add(a_idx)
                conflict_indices.add(b_idx)
                req_a = updated_reqs[a_idx]
                req_b = updated_reqs[b_idx]
                q_combined = " ".join(
                    q
                    for q in (req_a.clarification_question, req_b.clarification_question)
                    if q
                )
                has_explicit_conflict_q = (
                    bool(q_combined)
                    and _matches_side(q_combined, side_a)
                    and _matches_side(q_combined, side_b)
                )
                quote_a = req_a.evidence[0].quote if req_a.evidence else req_a.name
                quote_b = req_b.evidence[0].quote if req_b.evidence else req_b.name
                req_a_question = (
                    req_a.clarification_question
                    if has_explicit_conflict_q
                    else (
                        f"How should the conflicting requirements '{req_a.name}' "
                        f"({quote_a!r}) and '{req_b.name}' ({quote_b!r}) be resolved?"
                    )
                )
                updated_reqs[a_idx] = Requirement.model_validate(
                    req_a.model_copy(
                        update={
                            "status": "unclear",
                            "priority": "high",
                            "clarification_question": req_a_question,
                        }
                    ).model_dump()
                )
                updated_reqs[b_idx] = Requirement.model_validate(
                    req_b.model_copy(
                        update={"status": "unclear", "priority": "high"}
                    ).model_dump()
                )

    return updated_reqs, conflict_indices


_GENERIC_SCOPE_MISSING_RE = re.compile(
    r"^(?:project\s+scope(?:\s+and\s+(?:features|pages))?|core\s+features(?:\s+and\s+scope)?)$",
    re.IGNORECASE,
)


def _filter_redundant_missing_information(
    sanitized_request: str,
    requirements: list[Requirement],
    missing_information: list,
    conflict_indices: set[int] | None = None,
) -> list:
    """Remove missing items already satisfied by confirmed deadlines, stated inline audiences, or active conflicts."""
    confirmed_deadlines = [
        req
        for req in requirements
        if req.category == "deadline" and req.status == "confirmed"
    ]
    has_general_confirmed_deadline = any(
        not _SUB_MILESTONE_DEADLINE_PATTERN.search(f"{req.name} {req.description}")
        for req in confirmed_deadlines
    )
    has_confirmed_deliverable = any(
        req.status == "confirmed" and req.category == "deliverable"
        for req in requirements
    )
    confirmed_functional_count = sum(
        1
        for req in requirements
        if req.status == "confirmed" and req.category in {"feature", "integration"}
    )
    is_detailed_complete_spec = (
        has_confirmed_deliverable
        and has_general_confirmed_deadline
        and confirmed_functional_count >= 2
    )
    has_inline_audience = bool(_INLINE_AUDIENCE_PATTERN.search(sanitized_request))
    active_conflicts = bool(conflict_indices)
    conflict_tokens: set[str] = set()
    if conflict_indices:
        for idx in conflict_indices:
            if 0 <= idx < len(requirements):
                conflict_tokens |= _concept_tokens(
                    f"{requirements[idx].name} {requirements[idx].description}"
                )

    filtered = []
    for item in missing_information:
        if item.category == "deadline" and has_general_confirmed_deadline:
            continue
        if (
            item.category == "deadline"
            and confirmed_deadlines
            and not _FINAL_MILESTONE_PATTERN.search(f"{item.name} {item.description}")
        ):
            continue
        if has_inline_audience and item.category == "audience":
            continue
        if (
            is_detailed_complete_spec
            and item.category == "scope"
            and _GENERIC_SCOPE_MISSING_RE.match(item.name.strip())
        ):
            continue
        if active_conflicts:
            if (
                item.category == "scope"
                and _GENERIC_SCOPE_MISSING_RE.match(item.name.strip())
            ):
                continue
            if item.category in _SPECULATIVE_CONFLICT_MISSING_CATEGORIES:
                trig = _CATEGORY_TRIGGER_PATTERNS.get(item.category)
                if trig is None or not trig.search(sanitized_request):
                    continue
            if item.category != "deadline" and (
                _concept_tokens(f"{item.name} {item.description}") & conflict_tokens
            ):
                continue
        filtered.append(item.model_copy(deep=True))
    return filtered


_UNREQUESTED_REGION_LAWS = (
    "ferpa",
    "coppa",
    "ccpa",
    "cpra",
    "pipeda",
    "lgpd",
    "gdpr",
)
_REGION_LAW_PATTERN = re.compile(
    r"\b(?:" + "|".join(_UNREQUESTED_REGION_LAWS) + r")\b",
    re.IGNORECASE,
)


def _neutralize_compliance_text(text: str, sanitized_request: str) -> str:
    lower_req = sanitized_request.lower()
    if not _REGION_LAW_PATTERN.search(text):
        return text

    def _replace_if_unrequested(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.lower() in lower_req:
            return token
        return "security, privacy, and applicable regulatory"

    updated = _REGION_LAW_PATTERN.sub(_replace_if_unrequested, text)
    updated = re.sub(
        r"\bUS\s+(security,\s+privacy,\s+and\s+applicable\s+regulatory)",
        r"\1",
        updated,
        flags=re.IGNORECASE,
    )
    updated = re.sub(r"\s+", " ", updated).strip()
    return updated


def _sanitize_unrequested_compliance_references(
    sanitized_request: str,
    requirements: list[Requirement],
    missing_information: list,
) -> tuple[list[Requirement], list]:
    """Replace unrequested region-specific statute names with neutral security/privacy wording."""
    updated_reqs: list[Requirement] = []
    for req in requirements:
        req_q = (
            _neutralize_compliance_text(req.clarification_question, sanitized_request)
            if req.clarification_question
            else None
        )
        new_details = []
        for detail in req.unresolved_details:
            d_text = _neutralize_compliance_text(detail.detail, sanitized_request)
            d_q = (
                _neutralize_compliance_text(detail.clarification_question, sanitized_request)
                if detail.clarification_question
                else None
            )
            new_details.append(
                detail.model_copy(update={"detail": d_text, "clarification_question": d_q})
            )
        updated_reqs.append(
            Requirement.model_validate(
                req.model_copy(
                    update={
                        "clarification_question": req_q,
                        "unresolved_details": new_details,
                    }
                ).model_dump()
            )
        )

    updated_missing = []
    for item in missing_information:
        new_name = _neutralize_compliance_text(item.name, sanitized_request)
        if _REGION_LAW_PATTERN.search(item.name) and new_name.lower().startswith(
            "security, privacy"
        ):
            new_name = "Security, privacy, and applicable regulatory requirements"
        new_desc = _neutralize_compliance_text(item.description, sanitized_request)
        new_q = (
            _neutralize_compliance_text(item.clarification_question, sanitized_request)
            if item.clarification_question
            else None
        )
        updated_missing.append(
            item.model_copy(
                update={
                    "name": new_name,
                    "description": new_desc,
                    "clarification_question": new_q,
                }
            )
        )
    return updated_reqs, updated_missing


def verify_evidence_with_report(
    original_request: str,
    analysis: ProjectAnalysis,
) -> EvidenceVerificationResult:
    """Verify requirement evidence quotes independently of any LLM client."""

    sanitized_request = _strip_injection_clauses(original_request)
    verified_requirements: list[Requirement] = []
    rejected_records: list[RejectedEvidenceRecord] = []

    for requirement in analysis.requirements:
        valid_evidence: list[Evidence] = []
        requirement_rejections: list[RejectedEvidenceRecord] = []

        for evidence in requirement.evidence:
            cleaned_quote = evidence.quote.strip()

            if not cleaned_quote:
                requirement_rejections.append(
                    RejectedEvidenceRecord(
                        requirement_name=requirement.name,
                        quote=evidence.quote,
                        reason="Evidence quotation is empty or whitespace-only.",
                    )
                )
                continue

            if not _quote_exists_in_request(cleaned_quote, sanitized_request):
                reason = (
                    "Evidence quotation originates inside an untrusted instruction-override directive."
                    if _quote_exists_in_request(cleaned_quote, original_request)
                    else "Evidence quotation was not found in the original request."
                )
                requirement_rejections.append(
                    RejectedEvidenceRecord(
                        requirement_name=requirement.name,
                        quote=evidence.quote,
                        reason=reason,
                    )
                )
                continue

            valid_evidence.append(Evidence(quote=cleaned_quote))

        if not valid_evidence:
            for record in requirement_rejections:
                record.requirement_rejected = True
            if not requirement_rejections:
                requirement_rejections.append(
                    RejectedEvidenceRecord(
                        requirement_name=requirement.name,
                        quote="",
                        reason="Requirement has no supporting evidence quotations.",
                        requirement_rejected=True,
                    )
                )
            rejected_records.extend(requirement_rejections)
            logger.warning(
                "Rejected requirement '%s': no valid evidence found in original request.",
                requirement.name,
            )
            continue

        for record in requirement_rejections:
            logger.warning(
                "Removed invalid evidence quote %r from requirement '%s': %s",
                record.quote,
                requirement.name,
                record.reason,
            )
        rejected_records.extend(requirement_rejections)

        verified_requirement = requirement.model_copy(
            update={"evidence": valid_evidence}
        )
        # Re-run model validation to enforce confirmed-question & detail cleanup.
        verified_requirements.append(
            Requirement.model_validate(verified_requirement.model_dump())
        )

    verified_exclusions: list[ExplicitExclusion] = []
    for exclusion in analysis.explicit_exclusions:
        valid_exclusion_evidence: list[Evidence] = []
        exclusion_rejections: list[RejectedEvidenceRecord] = []

        for evidence in exclusion.evidence:
            cleaned_quote = evidence.quote.strip()
            if not cleaned_quote or not _quote_exists_in_request(
                cleaned_quote, sanitized_request
            ):
                reason = (
                    "Exclusion quotation originates inside an untrusted instruction-override directive."
                    if cleaned_quote
                    and _quote_exists_in_request(cleaned_quote, original_request)
                    else "Exclusion evidence quotation was not found in the original request."
                )
                exclusion_rejections.append(
                    RejectedEvidenceRecord(
                        requirement_name=f"Exclusion: {exclusion.item}",
                        quote=evidence.quote,
                        reason=reason,
                    )
                )
                continue
            valid_exclusion_evidence.append(Evidence(quote=cleaned_quote))

        if not valid_exclusion_evidence:
            for record in exclusion_rejections:
                record.requirement_rejected = True
            rejected_records.extend(exclusion_rejections)
            logger.warning(
                "Rejected explicit exclusion '%s': no valid evidence found in original request.",
                exclusion.item,
            )
            continue

        rejected_records.extend(exclusion_rejections)
        verified_exclusions.append(
            exclusion.model_copy(update={"evidence": valid_exclusion_evidence})
        )

    verified_requirements, verified_exclusions = (
        _reconcile_conflicting_exclusions_and_timelines(
            verified_requirements,
            verified_exclusions,
        )
    )
    verified_requirements, conflict_indices = _reconcile_conflicting_unclear_pairs(
        verified_requirements
    )
    filtered_missing = _filter_redundant_missing_information(
        sanitized_request,
        verified_requirements,
        analysis.missing_information,
        conflict_indices=conflict_indices,
    )
    verified_requirements, filtered_missing = (
        _sanitize_unrequested_compliance_references(
            sanitized_request,
            verified_requirements,
            filtered_missing,
        )
    )

    verified_analysis = ProjectAnalysis(
        project_summary=analysis.project_summary,
        requirements=verified_requirements,
        missing_information=filtered_missing,
        explicit_exclusions=verified_exclusions,
    )
    verified_analysis._rejected_evidence = rejected_records

    return EvidenceVerificationResult(
        analysis=verified_analysis,
        rejected_evidence=rejected_records,
    )


def verify_evidence(
    original_request: str,
    analysis: ProjectAnalysis,
) -> ProjectAnalysis:
    """Verify evidence quotes and return the sanitized ProjectAnalysis."""

    result = verify_evidence_with_report(original_request, analysis)
    return result.analysis
