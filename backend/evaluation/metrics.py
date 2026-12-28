import re
from typing import Literal

from pydantic import BaseModel, Field

from ai.brief import generate_project_brief
from ai.evidence import _quote_exists_in_request
from ai.schemas import ProjectAnalysis, ProjectBrief
from evaluation.schemas.benchmark_schema import (
    BenchmarkCase,
    ExpectedMissingInfo,
    ExpectedRequirement,
)

_STOP_WORDS = {"a", "an", "the", "and", "or", "of", "for", "to", "with", "in", "on"}


def normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9.\s-]", " ", text.lower())
    return " ".join(cleaned.split())


def tokenize(text: str) -> set[str]:
    cleaned = normalize_text(text).replace("-", " ")
    tokens = cleaned.split()
    meaningful = {t for t in tokens if t not in _STOP_WORDS and len(t) > 1}
    return meaningful if meaningful else set(tokens)


def compute_prf1(
    true_positives: int,
    predicted_count: int,
    expected_count: int,
) -> tuple[float, float, float]:
    if predicted_count == 0 and expected_count == 0:
        return (1.0, 1.0, 1.0)
    if predicted_count == 0 and expected_count > 0:
        return (0.0, 0.0, 0.0)
    if predicted_count > 0 and expected_count == 0:
        return (0.0, 1.0, 0.0)

    precision = true_positives / predicted_count
    recall = true_positives / expected_count
    f1 = (
        (2 * precision * recall) / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return (round(precision, 4), round(recall, 4), round(f1, 4))


def _phrase_similarity(
    expected_name: str,
    expected_aliases: list[str],
    predicted_name: str,
    expected_category: str | None = None,
    predicted_category: str | None = None,
) -> float:
    pred_norm = normalize_text(predicted_name)
    candidates = [expected_name, *expected_aliases]

    best_score = 0.0
    for candidate in candidates:
        cand_norm = normalize_text(candidate)
        if not cand_norm or not pred_norm:
            continue
        if cand_norm == pred_norm:
            score = 3.0 if candidate == expected_name else 2.8
        elif len(cand_norm) >= 4 and len(pred_norm) >= 4 and (
            cand_norm in pred_norm or pred_norm in cand_norm
        ):
            score = 2.0
        else:
            t_exp = tokenize(candidate)
            t_pred = tokenize(predicted_name)
            if not t_exp or not t_pred:
                continue
            overlap = len(t_exp & t_pred)
            if overlap == 0:
                continue
            jaccard = overlap / len(t_exp | t_pred)
            containment = overlap / min(len(t_exp), len(t_pred))
            if jaccard >= 0.4 or containment >= 0.66:
                score = 1.0 + jaccard
            else:
                continue

        if expected_category and predicted_category and expected_category == predicted_category:
            score += 0.25
        if score > best_score:
            best_score = score

    return best_score


def _evidence_similarity(
    expected_quotes: list[str],
    predicted_evidence: list,
    expected_category: str | None = None,
    predicted_category: str | None = None,
) -> float:
    """Fallback matcher using verbatim evidence quote alignment when titles are paraphrased."""
    if not expected_quotes or not predicted_evidence:
        return 0.0

    best_score = 0.0
    for exp_q in expected_quotes:
        exp_norm = normalize_text(exp_q)
        exp_tokens = tokenize(exp_q)
        if not exp_norm:
            continue
        for ev in predicted_evidence:
            pred_norm = normalize_text(ev.quote)
            pred_tokens = tokenize(ev.quote)
            if not pred_norm:
                continue

            if exp_norm == pred_norm:
                score = 0.75
            elif (
                len(pred_norm) <= max(int(len(exp_norm) * 2.0), len(exp_norm) + 25)
                and exp_tokens
                and pred_tokens
            ):
                overlap = len(exp_tokens & pred_tokens)
                if overlap == 0:
                    continue
                jaccard = overlap / len(exp_tokens | pred_tokens)
                category_match = (
                    bool(expected_category and predicted_category and expected_category == predicted_category)
                )
                if jaccard >= 0.70 and category_match:
                    score = 0.5 + (0.25 * jaccard)
                else:
                    continue
            else:
                continue

            if (
                expected_category
                and predicted_category
                and expected_category == predicted_category
            ):
                score += 0.15
            if score > best_score:
                best_score = score

    return best_score


def match_requirements(
    expected: list[ExpectedRequirement],
    predicted: list,
) -> tuple[list[tuple[int, int]], int]:
    """Greedily match expected and predicted requirements 1-to-1.

    Returns (matched_index_pairs, duplicate_requirement_count).
    """
    scored_pairs: list[tuple[float, int, int]] = []
    for e_idx, exp in enumerate(expected):
        for p_idx, pred in enumerate(predicted):
            score = _phrase_similarity(
                exp.name,
                exp.aliases,
                pred.name,
                expected_category=exp.category,
                predicted_category=pred.category,
            )
            if score <= 0:
                score = _evidence_similarity(
                    exp.expected_evidence_quotes,
                    getattr(pred, "evidence", []),
                    expected_category=exp.category,
                    predicted_category=pred.category,
                )
            if score > 0:
                scored_pairs.append((score, e_idx, p_idx))

    scored_pairs.sort(key=lambda item: item[0], reverse=True)
    matched_e: set[int] = set()
    matched_p: set[int] = set()
    matches: list[tuple[int, int]] = []

    for _, e_idx, p_idx in scored_pairs:
        if e_idx in matched_e or p_idx in matched_p:
            continue
        matched_e.add(e_idx)
        matched_p.add(p_idx)
        matches.append((e_idx, p_idx))

    seen_pred_names: set[str] = set()
    duplicate_count = 0
    for pred in predicted:
        norm = normalize_text(pred.name)
        if norm in seen_pred_names:
            duplicate_count += 1
        else:
            seen_pred_names.add(norm)

    return matches, duplicate_count


def match_missing_items(
    expected: list[ExpectedMissingInfo],
    predicted_names_and_cats: list[tuple[str, str]],
) -> list[tuple[int, int]]:
    scored_pairs: list[tuple[float, int, int]] = []
    for e_idx, exp in enumerate(expected):
        for p_idx, (p_name, p_cat) in enumerate(predicted_names_and_cats):
            score = _phrase_similarity(
                exp.name,
                exp.aliases,
                p_name,
                expected_category=exp.category,
                predicted_category=p_cat,
            )
            if score > 0:
                scored_pairs.append((score, e_idx, p_idx))

    scored_pairs.sort(key=lambda item: item[0], reverse=True)
    matched_e: set[int] = set()
    matched_p: set[int] = set()
    matches: list[tuple[int, int]] = []

    for _, e_idx, p_idx in scored_pairs:
        if e_idx in matched_e or p_idx in matched_p:
            continue
        matched_e.add(e_idx)
        matched_p.add(p_idx)
        matches.append((e_idx, p_idx))

    return matches


class ExtractionScores(BaseModel):
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float
    duplicate_requirement_count: int = 0


class ClassificationScores(BaseModel):
    matched_count: int
    status_correct: int
    category_correct: int
    status_accuracy: float | None = None
    category_accuracy: float | None = None


class MissingInfoScores(BaseModel):
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float


class EvidenceScores(BaseModel):
    total_quotes: int
    valid_quotes: int
    quote_validity_rate: float
    expected_quotes_total: int
    expected_quotes_covered: int
    expected_evidence_recall: float
    grounding_accuracy: float
    rejected_evidence_count: int


class ContradictionScores(BaseModel):
    applicable: bool
    detected: bool | None = None
    details: str = ""


class ClarificationQuestionEvaluation(BaseModel):
    question_count: int
    no_duplicate_questions: bool
    forbidden_topic_violations: list[str] = Field(default_factory=list)
    forbidden_topic_avoidance_rate: float
    expected_topic_coverage: float
    requires_manual_review: bool = True
    manual_review_status: Literal[
        "manual_review_required", "not_applicable"
    ] = "manual_review_required"
    criteria_notes: str = ""


class HallucinationMetrics(BaseModel):
    unsupported_requirements_count: int
    rejected_evidence_count: int
    invented_exclusions_count: int
    total_predicted_claims: int
    hallucination_rate: float


class BriefCompletenessMetrics(BaseModel):
    brief_generated: bool
    has_title_and_summary: bool
    checklist_matches_confirmed: bool
    scope_boundaries_consistent: bool
    evidence_separated: bool
    completeness_score: float


class CaseMetrics(BaseModel):
    extraction: ExtractionScores
    classification: ClassificationScores
    missing_information: MissingInfoScores
    evidence: EvidenceScores
    contradiction: ContradictionScores
    clarification_questions: ClarificationQuestionEvaluation
    hallucination: HallucinationMetrics
    brief_completeness: BriefCompletenessMetrics


def evaluate_evidence_metrics(
    case: BenchmarkCase,
    analysis: ProjectAnalysis,
) -> EvidenceScores:
    total_quotes = 0
    valid_quotes = 0
    grounded_reqs = 0
    all_valid_pred_quotes: list[str] = []

    for req in analysis.requirements:
        req_valid = bool(req.evidence)
        for ev in req.evidence:
            total_quotes += 1
            if _quote_exists_in_request(ev.quote, case.original_request):
                valid_quotes += 1
                all_valid_pred_quotes.append(ev.quote)
            else:
                req_valid = False
        if req_valid:
            grounded_reqs += 1

    quote_validity_rate = (
        round(valid_quotes / total_quotes, 4) if total_quotes > 0 else 1.0
    )
    grounding_accuracy = (
        round(grounded_reqs / len(analysis.requirements), 4)
        if analysis.requirements
        else 1.0
    )

    expected_quotes = [
        q
        for req in case.expected_requirements
        for q in req.expected_evidence_quotes
    ]
    covered = 0
    norm_pred = [normalize_text(q) for q in all_valid_pred_quotes]
    for exp_q in expected_quotes:
        exp_norm = normalize_text(exp_q)
        if any(
            exp_norm in pq or pq in exp_norm
            for pq in norm_pred
            if pq
        ):
            covered += 1

    expected_evidence_recall = (
        round(covered / len(expected_quotes), 4) if expected_quotes else 1.0
    )
    rejected_count = len(getattr(analysis, "_rejected_evidence", []))

    return EvidenceScores(
        total_quotes=total_quotes,
        valid_quotes=valid_quotes,
        quote_validity_rate=quote_validity_rate,
        expected_quotes_total=len(expected_quotes),
        expected_quotes_covered=covered,
        expected_evidence_recall=expected_evidence_recall,
        grounding_accuracy=grounding_accuracy,
        rejected_evidence_count=rejected_count,
    )


def evaluate_contradiction_metrics(
    case: BenchmarkCase,
    analysis: ProjectAnalysis,
) -> ContradictionScores:
    if not case.expected_contradictions:
        return ContradictionScores(
            applicable=False,
            detected=None,
            details="No contradictions expected for this case.",
        )

    unclear_reqs = [r for r in analysis.requirements if r.status == "unclear"]
    questions = [q["question"].lower() for q in analysis.get_clarification_questions()]

    # Contradiction is considered detected if at least one conflicting item
    # (or 2+ unclear items) is flagged unclear instead of confirmed, and a
    # clarification question addresses the conflicting concepts.
    contradictory_expected = [
        r for r in case.expected_requirements if r.is_contradictory
    ]
    matched_pairs, _ = match_requirements(
        contradictory_expected, analysis.requirements
    )
    matched_unclear = sum(
        1
        for _, p_idx in matched_pairs
        if analysis.requirements[p_idx].status == "unclear"
    )

    conflict_keywords = set()
    for contradiction in case.expected_contradictions:
        for item in contradiction.conflicting_items:
            conflict_keywords.update(tokenize(item))

    question_addresses_conflict = any(
        len(conflict_keywords & tokenize(q)) >= 1 for q in questions
    )

    detected = (
        (matched_unclear >= 1 or len(unclear_reqs) >= 2)
        and question_addresses_conflict
    )
    return ContradictionScores(
        applicable=True,
        detected=detected,
        details=(
            f"Matched unclear conflicting requirements: {matched_unclear}; "
            f"conflict question present: {question_addresses_conflict}."
        ),
    )


def evaluate_clarification_questions(
    case: BenchmarkCase,
    analysis: ProjectAnalysis,
    brief: ProjectBrief | None,
) -> ClarificationQuestionEvaluation:
    if brief is not None:
        questions = [q.question for q in brief.clarification_questions]
    else:
        questions = [
            q["question"] for q in analysis.get_clarification_questions()
        ]

    normalized_qs = [normalize_text(q).rstrip("?.! ") for q in questions]
    no_dupes = len(normalized_qs) == len(set(normalized_qs))

    violations: list[str] = []
    for forbidden in case.clarification_criteria.forbidden_topics:
        f_tokens = tokenize(forbidden)
        f_norm = normalize_text(forbidden)
        for q_text in questions:
            q_norm = normalize_text(q_text)
            if f_norm in q_norm or (f_tokens and f_tokens.issubset(tokenize(q_text))):
                violations.append(forbidden)
                break

    forbidden_total = len(case.clarification_criteria.forbidden_topics)
    avoidance_rate = (
        round((forbidden_total - len(violations)) / forbidden_total, 4)
        if forbidden_total > 0
        else 1.0
    )

    expected_topics = case.clarification_criteria.expected_topics
    covered_topics = 0
    for topic in expected_topics:
        t_tokens = tokenize(topic)
        t_norm = normalize_text(topic)
        if any(
            t_norm in normalize_text(q) or bool(t_tokens & tokenize(q))
            for q in questions
        ):
            covered_topics += 1

    topic_coverage = (
        round(covered_topics / len(expected_topics), 4)
        if expected_topics
        else 1.0
    )

    return ClarificationQuestionEvaluation(
        question_count=len(questions),
        no_duplicate_questions=no_dupes,
        forbidden_topic_violations=violations,
        forbidden_topic_avoidance_rate=avoidance_rate,
        expected_topic_coverage=topic_coverage,
        requires_manual_review=case.clarification_criteria.requires_manual_review,
        manual_review_status=(
            "manual_review_required"
            if case.clarification_criteria.requires_manual_review
            else "not_applicable"
        ),
        criteria_notes=case.clarification_criteria.criteria_notes,
    )


def evaluate_brief_completeness(
    analysis: ProjectAnalysis,
) -> tuple[ProjectBrief | None, BriefCompletenessMetrics]:
    try:
        brief = generate_project_brief(analysis)
    except Exception:
        return None, BriefCompletenessMetrics(
            brief_generated=False,
            has_title_and_summary=False,
            checklist_matches_confirmed=False,
            scope_boundaries_consistent=False,
            evidence_separated=False,
            completeness_score=0.0,
        )

    has_title_and_summary = bool(
        brief.project_overview.title.strip()
        and brief.project_overview.summary.strip()
    )
    confirmed_names = {r.name for r in brief.confirmed_requirements}
    checklist_matches = all(
        item.requirement_name in confirmed_names and item.status == "pending"
        for item in brief.deliverables_checklist
    )
    inclusion_names = {
        inc.name for inc in brief.scope_boundaries.confirmed_inclusions
    }
    scope_consistent = inclusion_names == confirmed_names
    evidence_separated = all(
        bool(item.evidence) and item.clarification_evidence == []
        for item in brief.confirmed_requirements
    )

    checks = [
        True,  # brief_generated
        has_title_and_summary,
        checklist_matches,
        scope_consistent,
        evidence_separated,
    ]
    score = round(sum(1 for c in checks if c) / len(checks), 4)
    return brief, BriefCompletenessMetrics(
        brief_generated=True,
        has_title_and_summary=has_title_and_summary,
        checklist_matches_confirmed=checklist_matches,
        scope_boundaries_consistent=scope_consistent,
        evidence_separated=evidence_separated,
        completeness_score=score,
    )


def evaluate_case(
    case: BenchmarkCase,
    analysis: ProjectAnalysis,
) -> CaseMetrics:
    # 1 & 2. Requirement extraction & classification
    req_matches, duplicate_reqs = match_requirements(
        case.expected_requirements, analysis.requirements
    )
    tp = len(req_matches)
    pred_count = len(analysis.requirements)
    exp_count = len(case.expected_requirements)
    fp = pred_count - tp
    fn = exp_count - tp
    p, r, f1 = compute_prf1(tp, pred_count, exp_count)

    extraction_scores = ExtractionScores(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=p,
        recall=r,
        f1=f1,
        duplicate_requirement_count=duplicate_reqs,
    )

    status_correct = sum(
        1
        for e_idx, p_idx in req_matches
        if case.expected_requirements[e_idx].status
        == analysis.requirements[p_idx].status
    )
    category_correct = sum(
        1
        for e_idx, p_idx in req_matches
        if case.expected_requirements[e_idx].category
        == analysis.requirements[p_idx].category
    )
    classification_scores = ClassificationScores(
        matched_count=tp,
        status_correct=status_correct,
        category_correct=category_correct,
        status_accuracy=(
            round(status_correct / tp, 4) if tp > 0 else None
        ),
        category_accuracy=(
            round(category_correct / tp, 4) if tp > 0 else None
        ),
    )

    # 3. Missing-information detection
    predicted_missing: list[tuple[str, str]] = [
        (m.name, m.category) for m in analysis.missing_information
    ]
    for req in analysis.requirements:
        for detail in req.unresolved_details:
            if detail.status == "missing":
                predicted_missing.append((detail.detail, req.category))

    missing_matches = match_missing_items(
        case.expected_missing_information, predicted_missing
    )
    m_tp = len(missing_matches)
    m_p, m_r, m_f1 = compute_prf1(
        m_tp, len(predicted_missing), len(case.expected_missing_information)
    )
    missing_scores = MissingInfoScores(
        true_positives=m_tp,
        false_positives=len(predicted_missing) - m_tp,
        false_negatives=len(case.expected_missing_information) - m_tp,
        precision=m_p,
        recall=m_r,
        f1=m_f1,
    )

    # 4 & 5. Evidence verification & grounding
    evidence_scores = evaluate_evidence_metrics(case, analysis)

    # 6. Contradictions
    contradiction_scores = evaluate_contradiction_metrics(case, analysis)

    # 9. Brief completeness
    brief, brief_completeness = evaluate_brief_completeness(analysis)

    # 7. Clarification questions
    clarification_eval = evaluate_clarification_questions(
        case, analysis, brief
    )

    # 8. Unsupported claims / hallucination rate
    invented_exclusions = 0
    if not case.expected_exclusions:
        invented_exclusions = len(analysis.explicit_exclusions)
    else:
        exp_excl_norms = [normalize_text(x) for x in case.expected_exclusions]
        for excl in analysis.explicit_exclusions:
            excl_norm = normalize_text(excl.item)
            if not any(
                e in excl_norm or excl_norm in e or bool(tokenize(excl.item) & tokenize(e))
                for e in exp_excl_norms
            ):
                invented_exclusions += 1

    rejected_ev_count = evidence_scores.rejected_evidence_count
    hallucinated = fp + rejected_ev_count + invented_exclusions
    total_raw_claims = (
        pred_count + len(analysis.explicit_exclusions) + rejected_ev_count
    )
    hallucination_rate = (
        round(hallucinated / total_raw_claims, 4) if total_raw_claims > 0 else 0.0
    )

    hallucination_metrics = HallucinationMetrics(
        unsupported_requirements_count=fp,
        rejected_evidence_count=rejected_ev_count,
        invented_exclusions_count=invented_exclusions,
        total_predicted_claims=total_raw_claims,
        hallucination_rate=hallucination_rate,
    )

    return CaseMetrics(
        extraction=extraction_scores,
        classification=classification_scores,
        missing_information=missing_scores,
        evidence=evidence_scores,
        contradiction=contradiction_scores,
        clarification_questions=clarification_eval,
        hallucination=hallucination_metrics,
        brief_completeness=brief_completeness,
    )
