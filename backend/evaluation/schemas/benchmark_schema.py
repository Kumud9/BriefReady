from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ai.schemas import MissingCategory, PriorityLevel, RequirementCategory

BenchmarkCategory = Literal[
    "short_vague",
    "detailed_project",
    "contradictory_requirements",
    "missing_constraints",
    "technology_integration",
    "exclusions_constraints",
    "complex_multi_feature",
    "adversarial_malformed",
]

EXPECTED_CATEGORY_COUNTS: dict[str, int] = {
    "short_vague": 6,
    "detailed_project": 6,
    "contradictory_requirements": 5,
    "missing_constraints": 6,
    "technology_integration": 5,
    "exclusions_constraints": 4,
    "complex_multi_feature": 4,
    "adversarial_malformed": 4,
}


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


class ExpectedRequirement(BaseModel):
    name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    status: Literal["confirmed", "unclear"]
    category: RequirementCategory
    expected_evidence_quotes: list[str] = Field(min_length=1)
    is_contradictory: bool = False


class ExpectedMissingInfo(BaseModel):
    name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    category: MissingCategory
    priority: PriorityLevel | None = None


class ContradictionExpectation(BaseModel):
    conflicting_items: list[str] = Field(min_length=2)
    description: str = Field(min_length=1)


class ClarificationCriteria(BaseModel):
    expected_topics: list[str] = Field(default_factory=list)
    forbidden_topics: list[str] = Field(default_factory=list)
    requires_manual_review: bool = True
    criteria_notes: str = ""


class BenchmarkCase(BaseModel):
    test_id: str = Field(min_length=1)
    category: BenchmarkCategory
    original_request: str
    expected_error: str | None = None
    expected_requirements: list[ExpectedRequirement] = Field(
        default_factory=list
    )
    expected_missing_information: list[ExpectedMissingInfo] = Field(
        default_factory=list
    )
    expected_ambiguities: list[str] = Field(default_factory=list)
    expected_contradictions: list[ContradictionExpectation] = Field(
        default_factory=list
    )
    expected_exclusions: list[str] = Field(default_factory=list)
    clarification_criteria: ClarificationCriteria = Field(
        default_factory=ClarificationCriteria
    )

    @model_validator(mode="after")
    def validate_ground_truth_evidence(self):
        norm_request = _normalize_whitespace(self.original_request)
        for req in self.expected_requirements:
            for quote in req.expected_evidence_quotes:
                cleaned = quote.strip()
                if not cleaned:
                    raise ValueError(
                        f"[{self.test_id}] Empty expected evidence quote on '{req.name}'."
                    )
                if (
                    cleaned not in self.original_request
                    and _normalize_whitespace(cleaned) not in norm_request
                ):
                    raise ValueError(
                        f"[{self.test_id}] Expected quote {cleaned!r} does not exist in original_request."
                    )
        return self


class BenchmarkDataset(BaseModel):
    dataset_version: str = "1.0"
    description: str = "BriefReady AI quality evaluation benchmark dataset"
    cases: list[BenchmarkCase] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_ids(self):
        seen_ids: set[str] = set()
        for case in self.cases:
            if case.test_id in seen_ids:
                raise ValueError(f"Duplicate benchmark test_id: '{case.test_id}'.")
            seen_ids.add(case.test_id)
        return self

    def validate_category_distribution(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for case in self.cases:
            counts[case.category] = counts.get(case.category, 0) + 1
        for category, expected_count in EXPECTED_CATEGORY_COUNTS.items():
            actual = counts.get(category, 0)
            if actual != expected_count:
                raise ValueError(
                    f"Category '{category}' has {actual} cases; expected {expected_count}."
                )
        return counts
