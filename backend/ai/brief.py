import re

from ai.evidence import verify_evidence
from ai.schemas import (
    AcceptanceCriterionItem,
    AssumptionRiskItem,
    ChecklistItem,
    ChecklistSection,
    ClarificationAnswerRecord,
    ClarificationEvidence,
    ClarificationQuestionItem,
    ConfirmedRequirementItem,
    ConfirmedTechnology,
    Evidence,
    MissingInformationItem,
    PendingScopeItem,
    PriorityLevel,
    ProjectAnalysis,
    ProjectBrief,
    ProjectObjective,
    ProjectOverview,
    ProjectTimeline,
    QuestionTopicGroup,
    Requirement,
    ScopeBoundaries,
    ScopeInclusionItem,
    UnclearRequirementItem,
)

_PRIORITY_ORDER: dict[str, int] = {
    "high": 0,
    "medium": 1,
    "low": 2,
}

_CHECKLIST_CATEGORIES = {
    "deliverable",
    "feature",
    "integration",
    "design",
    "technology",
    "constraint",
}

_CHECKLIST_SECTION_BY_CATEGORY: dict[str, ChecklistSection] = {
    "deliverable": "deliverables",
    "feature": "functional_requirements",
    "integration": "functional_requirements",
    "design": "functional_requirements",
    "technology": "technical_constraints",
    "constraint": "technical_constraints",
}

_PRIORITY_LABEL_BY_LEVEL: dict[PriorityLevel, str] = {
    "high": "P1: Blocks important project decisions or development.",
    "medium": "P2: Influences implementation, scope or delivery.",
    "low": "P3: Optional preferences or lower-impact details.",
}

_TOPIC_BY_CATEGORY: dict[str, str] = {
    "deadline": "Timeline & Deadlines",
    "integration": "Integrations & Payments",
    "design": "Design & User Experience",
    "feature": "Scope & Features",
    "deliverable": "Scope & Deliverables",
    "scope": "Scope & Features",
    "technology": "Technology & Architecture",
    "constraint": "Constraints & Requirements",
    "audience": "Target Audience",
    "roles": "User Roles & Permissions",
    "acceptance_criteria": "Acceptance Criteria",
    "content": "Content & Assets",
    "maintenance": "Maintenance & Support",
    "budget": "Budget & Commercials",
    "responsibility": "Responsibilities & Ownership",
    "other": "General",
}

_WHY_UNCLEAR_BY_PRIORITY: dict[PriorityLevel, str] = {
    "high": (
        "Clarifying this requirement is necessary because ambiguity here "
        "could materially impact project scope, security, architecture, cost, or delivery."
    ),
    "medium": (
        "Clarifying this requirement helps align implementation decisions "
        "and user experience expectations."
    ),
    "low": (
        "Optional preference (non-blocking) — clarifying this detail helps finalize "
        "visual styling and refinements without affecting core functional scope."
    ),
}


def _format_clarification_question(
    question_text: str | None,
    priority: PriorityLevel,
    category: str,
) -> str | None:
    if not question_text:
        return None
    cleaned = question_text.strip()
    if (
        priority == "low"
        and category in {"design", "content", "other"}
        and "optional" not in cleaned.lower()
    ):
        return f"Optional preference: {cleaned}"
    return cleaned


def _normalize_key(text: str) -> str:
    return " ".join(text.lower().split())


def _normalize_question_key(text: str) -> str:
    return _normalize_key(text).rstrip("?.! ")


def _derive_project_title(analysis: ProjectAnalysis) -> str:
    for req in analysis.requirements:
        if req.status == "confirmed" and req.category == "deliverable":
            return req.name.strip()

    for req in analysis.requirements:
        if req.status == "confirmed":
            return req.name.strip()

    summary = analysis.project_summary.strip()
    if not summary:
        return "Project Brief"

    cleaned = re.sub(
        r"^(build|create|develop|design|make)\s+(a|an|the)\s+",
        "",
        summary,
        flags=re.IGNORECASE,
    ).strip(" .")
    if not cleaned:
        return "Project Brief"

    words = cleaned.split()[:6]
    candidate = " ".join(words).rstrip(",.;:")
    return candidate[:1].upper() + candidate[1:]


def _build_checklist_title(
    name: str,
    description: str,
) -> str:
    desc = description.strip().rstrip(".")
    clean_name = name.strip()
    if _normalize_key(clean_name) in _normalize_key(desc):
        return f"{desc}."
    return f"{clean_name}: {desc}."


_TECH_ROLE_CATALOG: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bfastapi\b", re.IGNORECASE), "FastAPI", "backend"),
    (re.compile(r"\bdjango\b", re.IGNORECASE), "Django", "backend"),
    (re.compile(r"\bflask\b", re.IGNORECASE), "Flask", "backend"),
    (re.compile(r"\bnode\.?js\b", re.IGNORECASE), "Node.js", "backend"),
    (re.compile(r"\bexpress(?:\.js)?\b", re.IGNORECASE), "Express", "backend"),
    (re.compile(r"\bnestjs\b", re.IGNORECASE), "NestJS", "backend"),
    (re.compile(r"\bspring\s+boot\b", re.IGNORECASE), "Spring Boot", "backend"),
    (re.compile(r"\bpython\b", re.IGNORECASE), "Python", "backend"),
    (re.compile(r"\bnext\.?js\b", re.IGNORECASE), "Next.js", "frontend"),
    (re.compile(r"\breact\b", re.IGNORECASE), "React", "frontend"),
    (re.compile(r"\bvue(?:\.js)?\b", re.IGNORECASE), "Vue.js", "frontend"),
    (re.compile(r"\bangular\b", re.IGNORECASE), "Angular", "frontend"),
    (re.compile(r"\bsvelte(?:kit)?\b", re.IGNORECASE), "Svelte", "frontend"),
    (re.compile(r"\btailwind(?:\s+css)?\b", re.IGNORECASE), "Tailwind CSS", "frontend"),
    (re.compile(r"\bpostgresql\b|\bpostgres\b", re.IGNORECASE), "PostgreSQL", "database"),
    (re.compile(r"\bmysql\b", re.IGNORECASE), "MySQL", "database"),
    (re.compile(r"\bsqlite\b", re.IGNORECASE), "SQLite", "database"),
    (re.compile(r"\bmongodb\b", re.IGNORECASE), "MongoDB", "database"),
    (re.compile(r"\bsupabase\b", re.IGNORECASE), "Supabase", "database"),
    (re.compile(r"\bredis\b", re.IGNORECASE), "Redis", "cache"),
    (re.compile(r"\bdocker\b", re.IGNORECASE), "Docker", "infrastructure"),
    (re.compile(r"\baws\b", re.IGNORECASE), "AWS", "cloud"),
    (re.compile(r"\bgcp\b|\bgoogle\s+cloud\b", re.IGNORECASE), "Google Cloud", "cloud"),
    (re.compile(r"\bazure\b", re.IGNORECASE), "Azure", "cloud"),
    (re.compile(r"\btypescript\b", re.IGNORECASE), "TypeScript", "language"),
    (re.compile(r"\bgraphql\b", re.IGNORECASE), "GraphQL", "api"),
]

_ROLE_CONTEXT_PATTERN = re.compile(
    r"\b([A-Za-z][A-Za-z0-9.+_-]{1,30})\s+for\s+(?:the\s+)?(backend|frontend|database|db|cache|hosting|cloud|api)\b",
    re.IGNORECASE,
)


def _infer_technology_role(name: str, description: str = "") -> str:
    combined = f"{name} {description}"
    for pattern, _, default_role in _TECH_ROLE_CATALOG:
        if pattern.search(combined):
            return default_role
    lowered = combined.lower()
    for role in ("backend", "frontend", "database", "cache", "cloud"):
        if role in lowered:
            return role
    return "technology"


def _is_technology_clarification(
    record: ClarificationAnswerRecord,
    analysis: ProjectAnalysis,
) -> bool:
    if not record.resolved:
        return False

    for req in analysis.requirements:
        if req.id == record.linked_item_id and req.category == "technology":
            return True
        if req.id == record.source_requirement_id and req.category == "technology":
            return True
        for detail in req.unresolved_details:
            if detail.id == record.linked_item_id and (
                req.category == "technology"
                or any(
                    kw in detail.detail.lower()
                    for kw in (
                        "technology",
                        "tech stack",
                        "stack",
                        "framework",
                        "database",
                        "backend",
                        "frontend",
                    )
                )
            ):
                return True

    for item in analysis.missing_information:
        if item.id == record.linked_item_id:
            if item.category == "technology":
                return True
            if any(
                kw in item.name.lower()
                for kw in (
                    "technology",
                    "tech stack",
                    "stack",
                    "framework",
                    "database",
                    "backend",
                    "frontend",
                )
            ):
                return True

    combined = f"{record.linked_item_name} {record.original_question}".lower()
    return any(
        kw in combined
        for kw in (
            "tech stack",
            "technology stack",
            "technologies",
            "which framework",
            "which database",
            "backend and database",
        )
    )


def _extract_technologies_from_clarification(
    record: ClarificationAnswerRecord,
) -> list[ConfirmedTechnology]:
    answer = record.answer
    evidence_entry = ClarificationEvidence(
        question_id=record.question_id,
        question=record.original_question,
        answer=record.answer,
        answered_at=record.answered_at,
    )

    contextual_roles: dict[str, str] = {}
    for match in _ROLE_CONTEXT_PATTERN.finditer(answer):
        tech_token = match.group(1).strip()
        role_token = match.group(2).lower()
        if role_token == "db":
            role_token = "database"
        contextual_roles[_normalize_key(tech_token)] = role_token

    found: list[ConfirmedTechnology] = []
    seen_names: set[str] = set()

    # Match catalog technologies first in order of appearance in the answer
    matches: list[tuple[int, str, str]] = []
    for pattern, canonical_name, default_role in _TECH_ROLE_CATALOG:
        m = pattern.search(answer)
        if m:
            matched_key = _normalize_key(m.group(0))
            role = contextual_roles.get(
                _normalize_key(canonical_name),
                contextual_roles.get(matched_key, default_role),
            )
            matches.append((m.start(), canonical_name, role))

    matches.sort(key=lambda item: item[0])
    for _, canonical_name, role in matches:
        norm = _normalize_key(canonical_name)
        if norm in seen_names:
            continue
        seen_names.add(norm)
        found.append(
            ConfirmedTechnology(
                name=canonical_name,
                description=f"{role.capitalize()} technology confirmed via client clarification.",
                role=role,
                confirmation_source="clarification",
                clarification_question_id=record.question_id,
                evidence=[],
                clarification_evidence=[evidence_entry],
            )
        )

    # Also capture any explicitly role-tagged technology not in the catalog
    for match in _ROLE_CONTEXT_PATTERN.finditer(answer):
        tech_token = match.group(1).strip()
        role_token = match.group(2).lower()
        if role_token == "db":
            role_token = "database"
        if tech_token.lower() in {"use", "using", "with", "both", "and", "the", "a", "an"}:
            continue
        norm = _normalize_key(tech_token)
        if norm in seen_names or (norm == "postgres" and "postgresql" in seen_names):
            continue
        seen_names.add(norm)
        found.append(
            ConfirmedTechnology(
                name=tech_token,
                description=f"{role_token.capitalize()} technology confirmed via client clarification.",
                role=role_token,
                confirmation_source="clarification",
                clarification_question_id=record.question_id,
                evidence=[],
                clarification_evidence=[evidence_entry],
            )
        )

    return found


_TIMEFRAME_PHRASE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(
        r"\b(?:within|in|for|by)\s+\d+\s+(?:business\s+)?(?:day|days|week|weeks|month|months|year|years)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b\d+\s+(?:business\s+)?(?:day|days|week|weeks|month|months|year|years)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b"),
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),
    re.compile(
        r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|"
        r"apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:,?\s+\d{4})?\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bq[1-4]\s*\d{4}\b", re.IGNORECASE),
    re.compile(
        r"\b(?:end\s+of\s+(?:this|next)\s+(?:week|month|quarter|year)|"
        r"end\s+of\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
        r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|"
        r"nov(?:ember)?|dec(?:ember)?))\b",
        re.IGNORECASE,
    ),
]


def _extract_delivery_timeframe(text: str) -> str:
    cleaned = text.strip().rstrip(".")
    for pattern in _TIMEFRAME_PHRASE_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            phrase = match.group(0).strip()
            return phrase[:1].upper() + phrase[1:]
    return cleaned


def _is_deadline_clarification(
    record: ClarificationAnswerRecord,
    analysis: ProjectAnalysis,
) -> bool:
    if not record.resolved:
        return False

    for item in analysis.missing_information:
        if item.id == record.linked_item_id and item.category == "deadline":
            return True

    for req in analysis.requirements:
        if req.id == record.linked_item_id and req.category == "deadline":
            return True
        if req.id == record.source_requirement_id and req.category == "deadline":
            return True
        for detail in req.unresolved_details:
            if detail.id == record.linked_item_id and (
                req.category == "deadline"
                or any(
                    kw in detail.detail.lower()
                    for kw in ("deadline", "delivery date", "timeframe", "launch date")
                )
            ):
                return True

    combined = f"{record.linked_item_name} {record.original_question}".lower()
    return any(
        kw in combined
        for kw in (
            "delivery date",
            "delivery deadline",
            "deadline",
            "timeframe",
            "launch date",
            "target date",
        )
    )


def _build_project_timeline(
    analysis: ProjectAnalysis,
    resolved_clarifications: list[ClarificationAnswerRecord] | None,
) -> ProjectTimeline:
    # 1. Check explicitly confirmed deadline requirement from original request
    for req in analysis.requirements:
        if req.status == "confirmed" and req.category == "deadline":
            timeframe = _extract_delivery_timeframe(
                req.evidence[0].quote if req.evidence else req.description
            )
            return ProjectTimeline(
                delivery_timeframe=timeframe,
                confirmation_source="original_request",
                clarification_question_id=None,
                evidence=list(req.evidence),
                clarification_evidence=[],
            )

    # 2. Check resolved deadline clarification answers
    for record in reversed(resolved_clarifications or []):
        if _is_deadline_clarification(record, analysis):
            original_evidence: list[Evidence] = []
            for item in analysis.missing_information:
                if item.id == record.linked_item_id:
                    original_evidence = list(item.evidence)
                    break
            return ProjectTimeline(
                delivery_timeframe=_extract_delivery_timeframe(record.answer),
                confirmation_source="clarification",
                clarification_question_id=record.question_id,
                evidence=original_evidence,
                clarification_evidence=[
                    ClarificationEvidence(
                        question_id=record.question_id,
                        question=record.original_question,
                        answer=record.answer,
                        answered_at=record.answered_at,
                    )
                ],
            )

    # 3. Unresolved / unspecified deadline
    pending_evidence: list[Evidence] = []
    for item in analysis.missing_information:
        if item.category == "deadline" and not item.resolved:
            pending_evidence = list(item.evidence)
            break
    return ProjectTimeline(
        delivery_timeframe=None,
        confirmation_source="unspecified",
        clarification_question_id=None,
        evidence=pending_evidence,
        clarification_evidence=[],
    )


def _derive_clarified_description(requirement: Requirement) -> str:
    base = requirement.description.strip().rstrip(".")
    resolved_details = [
        d
        for d in requirement.unresolved_details
        if d.resolved and d.clarification_evidence
    ]
    detail_q_ids = {
        ce.question_id
        for d in resolved_details
        for ce in d.clarification_evidence
    }
    direct_clarifications = [
        ce
        for ce in requirement.clarification_evidence
        if ce.question_id not in detail_q_ids
    ]

    derived = base

    for ce in direct_clarifications:
        answer = ce.answer.strip().rstrip(".")
        if not answer:
            continue

        # Normalize imperative base like "Send reminders..." -> "The application should send reminders..."
        if re.match(r"^(?:send|remind|allow|support|enable|provide)\b", derived, re.IGNORECASE):
            derived = f"The application should {derived[0].lower()}{derived[1:]}"

        # Extract meaningful tail from answers like "Send reminders through both email and browser notifications"
        cleaned_answer = re.sub(
            r"^(?:send\s+(?:the\s+)?reminders|use|using|yes,?\s*)\s*",
            "",
            answer,
            flags=re.IGNORECASE,
        ).strip()

        if re.match(
            r"^(?:through|via|using|with|by|over|on|in|for)\b",
            cleaned_answer,
            flags=re.IGNORECASE,
        ):
            clause = f"{cleaned_answer[0].lower()}{cleaned_answer[1:]}"
            if _normalize_key(clause) not in _normalize_key(derived):
                derived = f"{derived} {clause}"
        elif any(
            kw in ce.question.lower()
            for kw in ("through", "channel", "notification", "email", "browser")
        ):
            clause = f"through {cleaned_answer[0].lower()}{cleaned_answer[1:]}"
            if _normalize_key(cleaned_answer) not in _normalize_key(derived):
                derived = f"{derived} {clause}"
        elif _normalize_key(cleaned_answer) not in _normalize_key(derived):
            derived = f"{derived} ({cleaned_answer})"

    if resolved_details:
        detail_notes = []
        for d in resolved_details:
            ans = d.clarification_evidence[-1].answer.strip().rstrip(".")
            if ans and _normalize_key(ans) not in _normalize_key(derived):
                detail_notes.append(f"{d.detail}: {ans}")
        if detail_notes:
            derived = f"{derived} ({'; '.join(detail_notes)})"

    return f"{derived.rstrip('.')}."


_AMBIGUITY_MARKERS = (
    "unclear",
    "undefined",
    "unspecified",
    "ambiguous",
    "not defined",
    "not specified",
    "not provided",
    "missing",
    "conflicting",
    "conflict",
    "without defining",
    "vague",
    "has not been",
    "have not been",
)


def _describe_unresolved_aspect(requirement: Requirement) -> str:
    active_details = [
        d.detail for d in requirement.unresolved_details if not d.resolved
    ]
    if active_details:
        return f"The following aspects remain unspecified: {', '.join(active_details)}."

    desc = requirement.description.strip()
    desc_lower = desc.lower()
    if any(marker in desc_lower for marker in _AMBIGUITY_MARKERS):
        return desc

    question = (requirement.clarification_question or "").strip()
    if question:
        q_body = question.rstrip("?.! ")
        q_lower = q_body.lower()

        match = re.match(
            r"^(?:which|what)\s+(.+?)\s+(?:should be used|should be included|are needed|are required|should be implemented|do you prefer|do you want|is needed|is required)\b",
            q_body,
            flags=re.IGNORECASE,
        )
        if match:
            subject = match.group(1).strip()
            verb = "have" if subject.endswith("s") else "has"
            return f"The {subject} {verb} not been specified."

        match_how = re.match(
            r"^how\s+should\s+(.+)$",
            q_body,
            flags=re.IGNORECASE,
        )
        if match_how:
            return f"The behavior for {match_how.group(1).strip()} has not been specified."

        if any(
            token in q_lower
            for token in ("email", "sms", "push", "channel", "notification")
        ):
            return (
                f"The notification delivery channel for '{requirement.name}' "
                "has not been specified."
            )

        if any(token in q_lower for token in ("when", "frequency", "timing", "schedule")):
            return (
                f"The timing and scheduling rules for '{requirement.name}' "
                "have not been specified."
            )

    return (
        f"Specific scope or behavior details for '{requirement.name}' "
        "have not been specified."
    )


def _merge_evidence(requirements: list[Requirement]) -> list[Evidence]:
    merged: list[Evidence] = []
    seen_quotes: set[str] = set()
    for req in requirements:
        for ev in req.evidence:
            if ev.quote not in seen_quotes:
                seen_quotes.add(ev.quote)
                merged.append(ev)
    return merged


def _join_phrases(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _extract_deliverable_purpose(deliverable: Requirement) -> str:
    desc = deliverable.description.strip().rstrip(".")
    stripped = re.sub(
        r"^(?:build|create|develop|design|provide|deliver|make)\s+",
        "",
        desc,
        flags=re.IGNORECASE,
    ).strip()
    if stripped and _normalize_key(stripped) != _normalize_key(deliverable.name):
        words = stripped.split()
        first_lower = words[0].lower()
        if not (words[0].isupper() and len(words[0]) > 1):
            words[0] = first_lower
        normalized = " ".join(words)
        if first_lower in (
            "a",
            "an",
            "the",
            "students",
            "users",
            "customers",
            "clients",
            "teams",
            "businesses",
        ):
            return normalized
        article = "an" if first_lower[:1] in "aeiou" else "a"
        return f"{article} {normalized}"
    name = deliverable.name.strip()
    article = "an" if name[:1].lower() in "aeiou" else "a"
    return f"{article} {name}"


def _build_project_objectives(
    confirmed_reqs: list[Requirement],
) -> list[ProjectObjective]:
    if not confirmed_reqs:
        return []

    deliverables = [r for r in confirmed_reqs if r.category == "deliverable"]
    features = [r for r in confirmed_reqs if r.category == "feature"]
    integrations = [r for r in confirmed_reqs if r.category == "integration"]
    designs = [r for r in confirmed_reqs if r.category == "design"]
    constraints = [r for r in confirmed_reqs if r.category == "constraint"]

    objectives: list[ProjectObjective] = []

    if deliverables:
        primary = deliverables[0]
        purpose = _extract_deliverable_purpose(primary)
        evidence_sources = [primary, *deliverables[1:2]]

        thematic_clauses: list[str] = []
        if features:
            thematic_clauses.append("core user workflows")
            evidence_sources.extend(features[:2])
        if integrations:
            thematic_clauses.append("external service integrations")
            evidence_sources.extend(integrations[:2])
        if designs:
            thematic_clauses.append("responsive user experience")
            evidence_sources.extend(designs[:1])

        if thematic_clauses:
            objectives.append(
                ProjectObjective(
                    objective=(
                        f"Provide {purpose} supporting "
                        f"{_join_phrases(thematic_clauses)}."
                    ),
                    evidence=_merge_evidence(evidence_sources),
                )
            )
        else:
            objectives.append(
                ProjectObjective(
                    objective=f"Provide {purpose} aligned with the client's confirmed scope.",
                    evidence=_merge_evidence(evidence_sources),
                )
            )
    elif features or integrations:
        thematic_clauses = []
        evidence_sources = []
        if features:
            thematic_clauses.append("requested functional workflows")
            evidence_sources.extend(features[:2])
        if integrations:
            thematic_clauses.append("external service integrations")
            evidence_sources.extend(integrations[:2])
        objectives.append(
            ProjectObjective(
                objective=f"Deliver {_join_phrases(thematic_clauses)} as specified.",
                evidence=_merge_evidence(evidence_sources),
            )
        )

    for constraint in constraints[:2]:
        objectives.append(
            ProjectObjective(
                objective=f"Meet the stated operational requirement: {constraint.description.rstrip('.')}.",
                evidence=list(constraint.evidence),
            )
        )

    return objectives


def _build_priority_reason(
    priority: PriorityLevel,
    topic: str,
    linked_name: str,
    linked_type: str,
) -> tuple[str, str]:
    standard_label = _PRIORITY_LABEL_BY_LEVEL[priority]
    if priority == "high":
        reason = (
            f"Assigned P1 because '{linked_name}' ({topic}) directly affects core scope, "
            "schedule feasibility, or technical commitments before implementation can proceed."
        )
    elif priority == "medium":
        reason = (
            f"Assigned P2 because clarifying '{linked_name}' ({topic}) shapes "
            "implementation details, user workflows, or delivery expectations."
        )
    else:
        reason = (
            f"Assigned P3 because '{linked_name}' ({topic}) covers optional preferences "
            "or lower-impact refinements."
        )
    if linked_type == "missing_information" and priority == "high":
        reason = (
            f"Assigned P1 because missing information for '{linked_name}' ({topic}) "
            "blocks project planning or technical implementation."
        )
    return standard_label, reason


def _generate_proposed_acceptance_criteria(
    confirmed_reqs: list[ConfirmedRequirementItem],
) -> list[AcceptanceCriterionItem]:
    """Derive specific, testable proposed acceptance criteria strictly from confirmed requirements."""
    criteria: list[AcceptanceCriterionItem] = []
    seen_texts: set[str] = set()
    counter = 0

    def _add(req: ConfirmedRequirementItem, text: str) -> None:
        nonlocal counter
        key = _normalize_key(text)
        if key in seen_texts:
            return
        seen_texts.add(key)
        counter += 1
        criteria.append(
            AcceptanceCriterionItem(
                id=f"ac-{counter}",
                criterion=text,
                requirement_id=req.id,
                requirement_name=req.name,
                category=req.category,
                evidence=list(req.evidence),
                confirmation_status="proposed",
                is_confirmed_requirement=False,
            )
        )

    def _has_kw(text: str, *keywords: str) -> bool:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b(?!\.)", text):
                return True
        return False

    for req in confirmed_reqs:
        combined = f"{req.name} {req.description}".lower()
        matched_specific = False

        if _has_kw(combined, "contact form", "inquiry form", "lead form", "feedback form"):
            matched_specific = True
            _add(req, "Required fields on the contact form are validated before submission.")
            _add(req, "Invalid email addresses are rejected with a clear validation error.")
            _add(req, "Successful form submission displays a confirmation message to the user.")

        if _has_kw(combined, "login", "sign in", "sign-in", "signup", "sign up", "authentication", "user account", "auth"):
            matched_specific = True
            _add(req, "Users can authenticate with valid credentials and receive clear validation errors for invalid input.")
            _add(req, "Protected endpoints and views reject unauthenticated access.")

        if req.category != "design" and _has_kw(combined, "payment", "payments", "checkout", "stripe", "paypal", "billing", "subscription"):
            matched_specific = True
            _add(req, "Checkout validates payment details and records transaction outcome before confirming completion.")
            _add(req, "Failed or cancelled payment attempts display an error message without finalizing an order.")

        if _has_kw(combined, "e-commerce", "ecommerce", "online store", "shopping cart", "cart", "product catalog"):
            matched_specific = True
            _add(req, "Product listings display item details and allow adding or removing items in the cart.")
            _add(req, "Cart totals recalculate accurately when item quantities change.")

        if _has_kw(combined, "reminder", "reminders", "notification", "notifications", "alert", "alerts"):
            matched_specific = True
            _add(req, f"Triggered notifications for '{req.name}' are delivered via the confirmed channel(s).")

        if _has_kw(combined, "booking", "appointment", "appointments", "reservation", "reservations", "scheduling"):
            matched_specific = True
            _add(req, "Booking flow prevents double-booking of unavailable slots and confirms successful reservations.")

        if _has_kw(combined, "search", "filter", "filtering", "dashboard", "analytics", "reporting"):
            matched_specific = True
            _add(req, f"'{req.name}' returns accurate results matching the applied query or filter criteria.")

        if _has_kw(combined, "mobile app", "ios", "android", "mobile-friendly", "responsive"):
            matched_specific = True
            _add(req, "Core screens and interactive controls remain usable without horizontal overflow on target mobile viewports.")

        if not matched_specific:
            if req.category == "deliverable":
                _add(req, f"Confirmed workflows for '{req.name}' load without runtime errors and match the agreed scope.")
            elif req.category == "integration":
                _add(req, f"'{req.name}' completes end-to-end data exchange and handles upstream errors gracefully.")
            elif req.category == "technology":
                _add(req, f"Implementation uses confirmed technology '{req.name}' as specified.")
            elif req.category == "constraint":
                _add(req, f"System behavior verifies compliance with stated constraint: {req.description.rstrip('.')}.")
            else:
                _add(req, f"'{req.name}' functions as described ({req.description.rstrip('.')}) and handles invalid input cleanly.")

    return criteria


def _generate_assumptions_and_risks(
    confirmed_reqs: list[ConfirmedRequirementItem],
    unclear_reqs: list[UnclearRequirementItem],
    missing_items: list[MissingInformationItem],
) -> list[AssumptionRiskItem]:
    """Build grounded Assumptions & Risks from actual ambiguities and missing gaps without promoting assumptions."""
    entries: list[AssumptionRiskItem] = []
    seen_descriptions: set[str] = set()
    counter = 0

    def _add(
        kind: str,
        description: str,
        source_reason: str,
        impact: str,
        action: str,
        status: str,
        linked_id: str | None = None,
        linked_name: str | None = None,
        evidence: list[Evidence] | None = None,
    ) -> None:
        nonlocal counter
        key = _normalize_key(description)
        if key in seen_descriptions:
            return
        seen_descriptions.add(key)
        counter += 1
        entries.append(
            AssumptionRiskItem(
                id=f"ar-{counter}",
                kind=kind,
                description=description,
                supporting_source_or_reason=source_reason,
                potential_impact=impact,
                recommended_action=action,
                confirmation_status=status,
                linked_item_id=linked_id,
                linked_item_name=linked_name,
                evidence=list(evidence or []),
            )
        )

    for missing in missing_items:
        if missing.category == "deadline":
            quote_note = (
                f"Original phrase '{missing.evidence[0].quote}' has no concrete date."
                if missing.evidence
                else "No target delivery date was stated in the client request."
            )
            _add(
                kind="risk",
                description="Delivery schedule is unconfirmed; milestone pacing and launch feasibility cannot be guaranteed.",
                source_reason=quote_note,
                impact="Scope or staffing expectations may conflict with the client's real deadline.",
                action=missing.clarification_question or "Confirm a concrete target launch date before committing schedule.",
                status="needs_clarification",
                linked_id=missing.id,
                linked_name=missing.field_name,
                evidence=missing.evidence,
            )
        elif missing.category == "budget":
            _add(
                kind="risk",
                description="Project budget range and commercial constraints are unspecified.",
                source_reason="No budget cap or pricing expectation was included in the request.",
                impact="Recommended architecture, third-party tools, or custom scope may exceed available budget.",
                action=missing.clarification_question or "Confirm target budget range before finalizing solution scope.",
                status="needs_clarification",
                linked_id=missing.id,
                linked_name=missing.field_name,
                evidence=missing.evidence,
            )
        elif missing.category in {"scope", "feature", "integration", "acceptance_criteria"}:
            _add(
                kind="risk",
                description=f"Missing decision on '{missing.field_name}': {missing.description}",
                source_reason="Identified as missing from the original request or requirement details.",
                impact="Effort estimates and implementation boundaries remain incomplete until decided.",
                action=missing.clarification_question or f"Clarify '{missing.field_name}' with the client.",
                status="needs_clarification",
                linked_id=missing.id,
                linked_name=missing.field_name,
                evidence=missing.evidence,
            )
        elif missing.category in {"content", "maintenance", "roles", "audience"}:
            _add(
                kind="assumption",
                description=f"Unconfirmed planning assumption regarding '{missing.field_name}': {missing.description}",
                source_reason=f"Not specified in the client request ({missing.category}).",
                impact="Responsibility gaps or rework could delay review and launch handoff.",
                action=missing.clarification_question or f"Confirm ownership and expectations for '{missing.field_name}'.",
                status="unconfirmed",
                linked_id=missing.id,
                linked_name=missing.field_name,
                evidence=missing.evidence,
            )

    for unclear in unclear_reqs:
        quote = unclear.original_evidence[0].quote if unclear.original_evidence else unclear.name
        _add(
            kind="risk",
            description=f"Ambiguous requirement '{unclear.name}': {unclear.what_remains_unclear}",
            source_reason=f"Original request wording: \"{quote}\".",
            impact="Implementation choices may diverge from client expectations and cause rework.",
            action=unclear.suggested_question or f"Confirm exact expectations for '{unclear.name}' before development.",
            status="needs_clarification",
            linked_id=unclear.id,
            linked_name=unclear.name,
            evidence=unclear.original_evidence,
        )

    if confirmed_reqs and not any(r.category == "technology" for r in confirmed_reqs):
        has_tech_missing = any(m.category == "technology" for m in missing_items)
        if has_tech_missing:
            _add(
                kind="assumption",
                description="Technology stack is not yet confirmed; architecture choices remain provisional.",
                source_reason="No technology or platform requirement was confirmed in the request.",
                impact="Hosting, integrations, and development estimates may change once a stack is chosen.",
                action="Confirm preferred framework, hosting, or platform constraints before technical setup.",
                status="unconfirmed",
            )

    return entries


def _build_topic_groups(
    questions: list[ClarificationQuestionItem],
) -> list[QuestionTopicGroup]:
    grouped: dict[str, list[ClarificationQuestionItem]] = {}
    for question in questions:
        grouped.setdefault(question.topic, []).append(question)

    topic_groups: list[QuestionTopicGroup] = []
    for topic, items in grouped.items():
        items.sort(key=lambda q: _PRIORITY_ORDER[q.priority])
        highest_priority = items[0].priority
        topic_groups.append(
            QuestionTopicGroup(
                topic=topic,
                highest_priority=highest_priority,
                questions=items,
            )
        )

    topic_groups.sort(key=lambda g: _PRIORITY_ORDER[g.highest_priority])
    return topic_groups


def generate_project_brief(
    analysis: ProjectAnalysis,
    original_request: str | None = None,
    resolved_clarifications: list[ClarificationAnswerRecord] | None = None,
    clarification_history: list[ClarificationAnswerRecord] | None = None,
    session_id: str | None = None,
) -> ProjectBrief:
    """Transform a verified ProjectAnalysis into an editable ProjectBrief."""

    if original_request is not None:
        if not original_request.strip():
            raise ValueError("Project request cannot be empty.")
        analysis = verify_evidence(original_request, analysis)

    summary = analysis.project_summary.strip()
    if not summary and not analysis.requirements:
        raise ValueError(
            "Cannot generate a project brief without a summary or requirements."
        )

    confirmed_requirements: list[ConfirmedRequirementItem] = []
    unclear_requirements: list[UnclearRequirementItem] = []
    missing_items: list[MissingInformationItem] = []
    checklist: list[ChecklistItem] = []
    confirmed_inclusions: list[ScopeInclusionItem] = []
    pending_confirmation: list[PendingScopeItem] = []
    confirmed_raw_reqs: list[Requirement] = []
    raw_questions: list[ClarificationQuestionItem] = []
    confirmed_technologies: list[ConfirmedTechnology] = []

    seen_missing_keys: set[str] = set()
    seen_question_keys: set[str] = set()
    seen_confirmed_keys: set[str] = set()
    seen_checklist_keys: set[str] = set()
    confirmed_counter = 0
    unclear_counter = 0
    missing_counter = 0
    checklist_counter = 0
    question_counter = 0

    def _next_question_id(preferred_id: str | None) -> str:
        nonlocal question_counter
        if preferred_id:
            return preferred_id
        question_counter += 1
        while f"q-{question_counter}" in used_question_ids:
            question_counter += 1
        return f"q-{question_counter}"

    used_req_ids = {
        req.id for req in analysis.requirements if req.id is not None
    }
    used_missing_ids = {
        item.id for item in analysis.missing_information if item.id is not None
    } | {
        detail.id
        for req in analysis.requirements
        for detail in req.unresolved_details
        if detail.id is not None
    }
    used_question_ids = (
        {req.question_id for req in analysis.requirements if req.question_id}
        | {
            detail.question_id
            for req in analysis.requirements
            for detail in req.unresolved_details
            if detail.question_id
        }
        | {
            item.question_id
            for item in analysis.missing_information
            if item.question_id
        }
    )

    def _add_question(
        topic: str,
        question_text: str | None,
        priority: PriorityLevel,
        linked_type: str,
        linked_id: str,
        linked_name: str,
        source_req_id: str | None = None,
        source_req_name: str | None = None,
        preferred_id: str | None = None,
    ) -> str | None:
        if not question_text:
            return None
        q_key = _normalize_question_key(question_text)
        if q_key in seen_question_keys:
            return None
        seen_question_keys.add(q_key)
        q_id = _next_question_id(preferred_id)
        used_question_ids.add(q_id)
        priority_label, priority_reason = _build_priority_reason(
            priority=priority,
            topic=topic,
            linked_name=linked_name,
            linked_type=linked_type,
        )
        raw_questions.append(
            ClarificationQuestionItem(
                id=q_id,
                topic=topic,
                question=question_text.strip(),
                priority=priority,
                priority_label=priority_label,
                priority_reason=priority_reason,
                linked_item_type=linked_type,
                linked_item_id=linked_id,
                linked_item_name=linked_name,
                source_requirement_id=source_req_id,
                source_requirement=source_req_name,
            )
        )
        return q_id

    for req in analysis.requirements:
        topic = _TOPIC_BY_CATEGORY.get(req.category, "General")

        if req.status == "confirmed":
            req_name_key = _normalize_key(req.name)
            if req_name_key not in seen_confirmed_keys:
                seen_confirmed_keys.add(req_name_key)
                confirmed_raw_reqs.append(req)
                if req.id is not None:
                    req_id = req.id
                else:
                    confirmed_counter += 1
                    while f"req-{confirmed_counter}" in used_req_ids:
                        confirmed_counter += 1
                    req_id = f"req-{confirmed_counter}"
                    used_req_ids.add(req_id)

                derived_description = _derive_clarified_description(req)

                confirmed_requirements.append(
                    ConfirmedRequirementItem(
                        id=req_id,
                        name=req.name,
                        description=derived_description,
                        category=req.category,
                        evidence=list(req.evidence),
                        clarification_evidence=list(req.clarification_evidence),
                        priority=req.priority,
                    )
                )
                confirmed_inclusions.append(
                    ScopeInclusionItem(
                        id=req_id,
                        name=req.name,
                        description=derived_description,
                        category=req.category,
                        evidence=list(req.evidence),
                        clarification_evidence=list(req.clarification_evidence),
                    )
                )

                if req.category == "technology":
                    confirmed_technologies.append(
                        ConfirmedTechnology(
                            name=req.name,
                            description=derived_description,
                            role=_infer_technology_role(req.name, derived_description),
                            confirmation_source="original_request",
                            clarification_question_id=None,
                            evidence=list(req.evidence),
                            clarification_evidence=[],
                        )
                    )

                if req.category in _CHECKLIST_CATEGORIES:
                    checklist_title = _build_checklist_title(
                        req.name, derived_description
                    )
                    checklist_key = _normalize_key(req.name)
                    title_key = _normalize_key(checklist_title)
                    if (
                        checklist_key not in seen_checklist_keys
                        and title_key not in seen_checklist_keys
                    ):
                        seen_checklist_keys.add(checklist_key)
                        seen_checklist_keys.add(title_key)
                        checklist_counter += 1
                        checklist.append(
                            ChecklistItem(
                                id=f"chk-{checklist_counter}",
                                title=checklist_title,
                                requirement_id=req_id,
                                requirement_name=req.name,
                                category=req.category,
                                checklist_section=_CHECKLIST_SECTION_BY_CATEGORY.get(
                                    req.category, "functional_requirements"
                                ),
                                priority=req.priority,
                                evidence=list(req.evidence),
                                clarification_evidence=list(
                                    req.clarification_evidence
                                ),
                                status="pending",
                                completed=False,
                            )
                        )
            else:
                req_id = next(
                    r.id
                    for r in confirmed_requirements
                    if _normalize_key(r.name) == req_name_key
                )
            parent_req_id = req_id
        else:
            if req.id is not None:
                unclear_id = req.id
            else:
                unclear_counter += 1
                while f"unclear-{unclear_counter}" in used_req_ids:
                    unclear_counter += 1
                unclear_id = f"unclear-{unclear_counter}"
                used_req_ids.add(unclear_id)
            parent_req_id = unclear_id
            unresolved_text = _describe_unresolved_aspect(req)
            formatted_req_q = _format_clarification_question(
                req.clarification_question, req.priority, req.category
            )
            has_active_details = any(not d.resolved for d in req.unresolved_details)
            unclear_requirements.append(
                UnclearRequirementItem(
                    id=unclear_id,
                    name=req.name,
                    original_evidence=list(req.evidence),
                    what_remains_unclear=unresolved_text,
                    why_clarification_is_needed=_WHY_UNCLEAR_BY_PRIORITY[
                        req.priority
                    ],
                    suggested_question=formatted_req_q,
                    priority=req.priority,
                    source_requirement_id=None,
                    source_requirement=None,
                )
            )
            if not has_active_details or formatted_req_q is not None:
                pending_confirmation.append(
                    PendingScopeItem(
                        name=req.name,
                        status="unclear",
                        priority=req.priority,
                        description=unresolved_text,
                        clarification_question=formatted_req_q,
                        source_requirement_id=unclear_id,
                        source_requirement=req.name,
                    )
                )
            _add_question(
                topic=topic,
                question_text=formatted_req_q,
                priority=req.priority,
                linked_type="unclear_requirement",
                linked_id=unclear_id,
                linked_name=req.name,
                source_req_id=None,
                source_req_name=None,
                preferred_id=req.question_id,
            )

        for detail in req.unresolved_details:
            if detail.resolved:
                continue
            if detail.status == "unclear":
                if detail.id is not None:
                    unclear_id = detail.id
                else:
                    unclear_counter += 1
                    while f"unclear-{unclear_counter}" in used_req_ids:
                        unclear_counter += 1
                    unclear_id = f"unclear-{unclear_counter}"
                    used_req_ids.add(unclear_id)
                detail_name = f"{req.name}: {detail.detail}"
                formatted_detail_q = _format_clarification_question(
                    detail.clarification_question, detail.priority, req.category
                )
                unclear_requirements.append(
                    UnclearRequirementItem(
                        id=unclear_id,
                        name=detail_name,
                        original_evidence=list(req.evidence),
                        what_remains_unclear=detail.detail,
                        why_clarification_is_needed=_WHY_UNCLEAR_BY_PRIORITY[
                            detail.priority
                        ],
                        suggested_question=formatted_detail_q,
                        priority=detail.priority,
                        source_requirement_id=parent_req_id,
                        source_requirement=req.name,
                    )
                )
                pending_confirmation.append(
                    PendingScopeItem(
                        name=detail_name,
                        status="unclear",
                        priority=detail.priority,
                        description=detail.detail,
                        clarification_question=formatted_detail_q,
                        source_requirement_id=parent_req_id,
                        source_requirement=req.name,
                    )
                )
                _add_question(
                    topic=topic,
                    question_text=formatted_detail_q,
                    priority=detail.priority,
                    linked_type="unclear_requirement",
                    linked_id=unclear_id,
                    linked_name=detail_name,
                    source_req_id=parent_req_id,
                    source_req_name=req.name,
                    preferred_id=detail.question_id,
                )
            else:
                detail_key = _normalize_key(detail.detail)
                if detail_key in seen_missing_keys:
                    continue
                seen_missing_keys.add(detail_key)
                if detail.id is not None:
                    missing_id = detail.id
                else:
                    missing_counter += 1
                    while f"missing-{missing_counter}" in used_missing_ids:
                        missing_counter += 1
                    missing_id = f"missing-{missing_counter}"
                    used_missing_ids.add(missing_id)
                formatted_detail_q = _format_clarification_question(
                    detail.clarification_question, detail.priority, req.category
                )
                missing_items.append(
                    MissingInformationItem(
                        id=missing_id,
                        field_name=detail.detail,
                        description=(
                            f"Unspecified detail for '{req.name}': {detail.detail}."
                        ),
                        category=req.category,
                        priority=detail.priority,
                        clarification_question=formatted_detail_q,
                        source_requirement_id=parent_req_id,
                        source_requirement=req.name,
                        evidence=[],
                    )
                )
                pending_confirmation.append(
                    PendingScopeItem(
                        name=detail.detail,
                        status="missing",
                        priority=detail.priority,
                        description=(
                            f"Unspecified detail for '{req.name}': {detail.detail}."
                        ),
                        clarification_question=formatted_detail_q,
                        source_requirement_id=parent_req_id,
                        source_requirement=req.name,
                    )
                )
                _add_question(
                    topic=topic,
                    question_text=formatted_detail_q,
                    priority=detail.priority,
                    linked_type="missing_information",
                    linked_id=missing_id,
                    linked_name=f"{req.name}: {detail.detail}",
                    source_req_id=parent_req_id,
                    source_req_name=req.name,
                    preferred_id=detail.question_id,
                )

    for item in analysis.missing_information:
        if item.resolved:
            continue
        item_key = _normalize_key(item.name)
        if item_key in seen_missing_keys:
            continue
        seen_missing_keys.add(item_key)
        if item.id is not None:
            missing_id = item.id
        else:
            missing_counter += 1
            while f"missing-{missing_counter}" in used_missing_ids:
                missing_counter += 1
            missing_id = f"missing-{missing_counter}"
            used_missing_ids.add(missing_id)
        topic = _TOPIC_BY_CATEGORY.get(item.category, "General")
        formatted_item_q = _format_clarification_question(
            item.clarification_question, item.priority, item.category
        )

        missing_items.append(
            MissingInformationItem(
                id=missing_id,
                field_name=item.name,
                description=item.description,
                category=item.category,
                priority=item.priority,
                clarification_question=formatted_item_q,
                evidence=list(item.evidence),
            )
        )
        pending_confirmation.append(
            PendingScopeItem(
                name=item.name,
                status="missing",
                priority=item.priority,
                description=item.description,
                clarification_question=formatted_item_q,
            )
        )
        _add_question(
            topic=topic,
            question_text=formatted_item_q,
            priority=item.priority,
            linked_type="missing_information",
            linked_id=missing_id,
            linked_name=item.name,
            preferred_id=item.question_id,
        )

    missing_items.sort(key=lambda m: _PRIORITY_ORDER[m.priority])
    pending_confirmation.sort(key=lambda p: _PRIORITY_ORDER[p.priority])
    raw_questions.sort(key=lambda q: _PRIORITY_ORDER[q.priority])
    topic_groups = _build_topic_groups(raw_questions)

    seen_tech_keys = {_normalize_key(t.name) for t in confirmed_technologies}
    for record in resolved_clarifications or []:
        if _is_technology_clarification(record, analysis):
            for tech in _extract_technologies_from_clarification(record):
                tech_key = _normalize_key(tech.name)
                if tech_key not in seen_tech_keys:
                    seen_tech_keys.add(tech_key)
                    confirmed_technologies.append(tech)

    objectives = _build_project_objectives(confirmed_raw_reqs)
    project_timeline = _build_project_timeline(
        analysis, resolved_clarifications
    )

    overview = ProjectOverview(
        title=_derive_project_title(analysis),
        summary=summary or _derive_project_title(analysis),
        objectives=objectives,
        confirmed_technologies=confirmed_technologies,
    )

    scope_boundaries = ScopeBoundaries(
        confirmed_inclusions=confirmed_inclusions,
        explicit_exclusions=list(analysis.explicit_exclusions),
        pending_confirmation=pending_confirmation,
    )

    proposed_acceptance_criteria = _generate_proposed_acceptance_criteria(
        confirmed_requirements
    )
    assumptions_and_risks = _generate_assumptions_and_risks(
        confirmed_requirements,
        unclear_requirements,
        missing_items,
    )

    return ProjectBrief(
        session_id=session_id,
        project_overview=overview,
        project_timeline=project_timeline,
        confirmed_requirements=confirmed_requirements,
        unclear_requirements=unclear_requirements,
        missing_information=missing_items,
        clarification_questions=raw_questions,
        clarification_questions_by_topic=topic_groups,
        resolved_clarifications=list(resolved_clarifications or []),
        clarification_history=list(
            clarification_history
            if clarification_history is not None
            else (resolved_clarifications or [])
        ),
        deliverables_checklist=checklist,
        proposed_acceptance_criteria=proposed_acceptance_criteria,
        assumptions_and_risks=assumptions_and_risks,
        scope_boundaries=scope_boundaries,
    )
