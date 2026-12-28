from app.models import AnalyzeResponse, BriefItem


def normalize_text(text: str) -> str:
    """Lowercase text and collapse extra whitespace into single spaces."""
    return " ".join(text.lower().split())


def has_valid_evidence(evidence: str | None, original_message: str) -> bool:
    """Return True if evidence is non-empty and appears in original_message."""
    if not evidence:
        return False

    normalized_evidence = normalize_text(evidence)
    if not normalized_evidence:
        return False

    normalized_message = normalize_text(original_message)
    return normalized_evidence in normalized_message


def _entry_matches_rejected_item(entry: str, rejected_item: BriefItem) -> bool:
    """Check if a checklist entry references a rejected item's value or field."""
    normalized_entry = normalize_text(entry)

    if rejected_item.value:
        normalized_value = normalize_text(rejected_item.value)
        if normalized_value and normalized_value in normalized_entry:
            return True

    normalized_field = normalize_text(rejected_item.field.replace("_", " "))
    if normalized_field and normalized_field in normalized_entry:
        return True

    return False


def enforce_evidence(
    response: AnalyzeResponse, original_message: str
) -> AnalyzeResponse:
    """Verify evidence for every item and clean up invalid items and checklist entries.

    Rule: no evidence, no confirmation.
    - Confirmed or unclear items without matching evidence become "missing"
      with value=None and evidence=None.
    - Missing items always have value=None and evidence=None.
    - Checklist entries that reference a rejected item are removed.
    """
    verified_items: list[BriefItem] = []
    rejected_items: list[BriefItem] = []

    for item in response.items:
        if item.status == "missing":
            verified_items.append(
                BriefItem(
                    field=item.field,
                    value=None,
                    status="missing",
                    evidence=None,
                )
            )
        elif has_valid_evidence(item.evidence, original_message):
            verified_items.append(item)
        else:
            rejected_items.append(item)
            verified_items.append(
                BriefItem(
                    field=item.field,
                    value=None,
                    status="missing",
                    evidence=None,
                )
            )

    cleaned_checklist = [
        entry
        for entry in response.checklist
        if not any(
            _entry_matches_rejected_item(entry, rejected)
            for rejected in rejected_items
        )
    ]

    return AnalyzeResponse(
        items=verified_items,
        questions=response.questions,
        checklist=cleaned_checklist,
    )
