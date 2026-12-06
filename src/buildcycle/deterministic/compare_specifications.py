"""compare_specifications - deterministic specification comparison for G2."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from buildcycle.models.primitives import (
    EvidenceId,
    EvidenceTier,
    RecordId,
    VerificationStatus,
)


@dataclass
class CandidateValue:
    value: Any
    unit: str | None
    evidence_id: EvidenceId
    tier: EvidenceTier
    specificity: str  # UNIT_LEVEL or MODEL_LEVEL
    verification_status: VerificationStatus


@dataclass
class ComparisonSpec:
    requirement_item_id: RecordId
    attribute_key: str
    operator: str  # EQ, GTE, LTE, RANGE, IN, EXISTS, TEXT_MATCH
    required_value: Any
    required_unit: str | None
    tolerance: dict | None
    mandatory: bool
    candidate_values: list[CandidateValue]
    subject_type: str = "EQUIPMENT"


@dataclass
class ComparisonResult:
    requirement_item_id: RecordId
    result: str  # MATCH, MISMATCH, WITHIN_TOLERANCE, UNCHECKED, UNVERIFIABLE, CONFLICTING
    reason: str
    normalised: dict
    conversion_notes: list[str]
    evidence_ids: list[EvidenceId]
    tier_used: EvidenceTier | None
    specificity_used: str | None
    basis: str | None  # MEASURED_OR_NAMEPLATE, DOCUMENTED_UNIT, SUPPLIER_CLAIM
    alternates: list[dict]


UNIT_CONVERSIONS = {
    ("kV", "V"): Decimal("1000"),
    ("V", "kV"): Decimal("0.001"),
    ("kA", "A"): Decimal("1000"),
    ("A", "kA"): Decimal("0.001"),
    ("kVA", "MVA"): Decimal("0.001"),
    ("MVA", "kVA"): Decimal("1000"),
    ("mm", "m"): Decimal("0.001"),
    ("m", "mm"): Decimal("1000"),
    ("cm", "m"): Decimal("0.01"),
    ("m", "cm"): Decimal("100"),
    ("Hz", "Hz"): Decimal("1"),
}


def normalize_unit(value: Any, from_unit: str | None, to_unit: str | None) -> tuple[Any, list[str]]:
    """Convert value from from_unit to to_unit using known conversions."""
    notes = []
    if from_unit is None or to_unit is None:
        return value, notes
    if from_unit == to_unit:
        return value, notes

    key = (from_unit, to_unit)
    if key not in UNIT_CONVERSIONS:
        return value, [f"UNIT_UNCONVERTIBLE: {from_unit} -> {to_unit}"]

    try:
        factor = UNIT_CONVERSIONS[key]
        if isinstance(value, (int, float, Decimal)):
            normalized = Decimal(str(value)) * factor
            notes.append(f"Converted {value} {from_unit} -> {normalized} {to_unit} (factor {factor})")
            return normalized, notes
    except (InvalidOperation, ValueError) as e:
        notes.append(f"Conversion error: {e}")

    return value, notes


def select_usable_values(candidates: list[CandidateValue]) -> tuple[list[CandidateValue], list[CandidateValue]]:
    """Select usable values per A3: highest tier, tie-break by specificity (UNIT_LEVEL > MODEL_LEVEL)."""
    if not candidates:
        return [], []

    tier_order = {EvidenceTier.T1: 4, EvidenceTier.T2: 3, EvidenceTier.T3: 2, EvidenceTier.T4: 1}
    max_tier = max(tier_order.get(c.tier, 0) for c in candidates)
    highest_tier = [c for c in candidates if tier_order.get(c.tier, 0) == max_tier]

    if len(highest_tier) == 1:
        return highest_tier, [c for c in candidates if c not in highest_tier]

    unit_level = [c for c in highest_tier if c.specificity == "UNIT_LEVEL"]
    if unit_level:
        return unit_level, [c for c in candidates if c not in unit_level]

    return highest_tier, [c for c in candidates if c not in highest_tier]


def check_supersession(candidates: list[CandidateValue]) -> CandidateValue | None:
    """Check if any candidate has supersedes_evidence_id linking to another."""
    for c in candidates:
        if c.evidence_id and hasattr(c, 'supersedes_evidence_id') and c.supersedes_evidence_id:
            return c
    return None


def apply_operator(required: Any, actual: Any, operator: str, tolerance: dict | None, unit: str | None) -> tuple[str, str]:
    """Apply comparison operator and return (result, reason)."""
    try:
        req = Decimal(str(required))
        act = Decimal(str(actual))
    except (InvalidOperation, ValueError, TypeError):
        if operator == "TEXT_MATCH":
            req_str = str(required).strip().lower()
            act_str = str(actual).strip().lower()
            if req_str == act_str:
                return "MATCH", "Text match after normalization"
            return "UNCHECKED", "TEXT_NOT_EQUAL_NEEDS_REVIEW"
        return "UNCHECKED", "VALUE_NON_NUMERIC"

    if operator == "EQ":
        if req == act:
            return "MATCH", "Values equal"
        return "MISMATCH", f"Required {req} {unit or ''}, got {act} {unit or ''}"

    if operator == "GTE":
        if act >= req:
            return "MATCH", f"Actual {act} >= required {req}"
        return "MISMATCH", f"Actual {act} < required {req}"

    if operator == "LTE":
        if act <= req:
            return "MATCH", f"Actual {act} <= required {req}"
        return "MISMATCH", f"Actual {act} > required {req}"

    if operator == "RANGE" and tolerance:
        tol_type = tolerance.get("type")
        tol_value = Decimal(str(tolerance.get("value", 0)))
        if tol_type == "ABS":
            if abs(act - req) <= tol_value:
                return "WITHIN_TOLERANCE", f"Within absolute tolerance {tol_value}"
        elif tol_type == "REL":
            if req != 0 and abs(act - req) / abs(req) <= tol_value:
                return "WITHIN_TOLERANCE", f"Within relative tolerance {tol_value}"
        return "MISMATCH", "Outside tolerance"

    if operator == "IN":
        if isinstance(required, list):
            if act in [Decimal(str(v)) for v in required]:
                return "MATCH", "Value in allowed set"
        return "MISMATCH", "Value not in allowed set"

    if operator == "EXISTS":
        return "MATCH", "Value exists"

    if operator == "TEXT_MATCH":
        req_str = str(required).strip().lower()
        act_str = str(actual).strip().lower()
        if req_str == act_str:
            return "MATCH", "Text match after normalization"
        return "UNCHECKED", "TEXT_NOT_EQUAL_NEEDS_REVIEW"

    return "UNCHECKED", f"Unknown operator {operator}"


def compare_specifications(
    subject_type: str,
    comparisons: list[ComparisonSpec]
) -> list[ComparisonResult]:
    """Main entry point for deterministic specification comparison."""
    results = []

    for spec in comparisons:
        candidate_values = spec.candidate_values
        alternates = []

        if not candidate_values:
            results.append(ComparisonResult(
                requirement_item_id=spec.requirement_item_id,
                result="UNCHECKED",
                reason="NO_VALUE",
                normalised={"required": spec.required_value, "actual": None, "unit": spec.required_unit},
                conversion_notes=[],
                evidence_ids=[],
                tier_used=None,
                specificity_used=None,
                basis=None,
                alternates=[]
            ))
            continue

        usable, lower_tier = select_usable_values(candidate_values)
        for c in lower_tier:
            alternates.append({
                "value": c.value,
                "unit": c.unit,
                "evidence_id": c.evidence_id,
                "tier": c.tier.value
            })

        if spec.subject_type == "EQUIPMENT":
            tier_order = {EvidenceTier.T1: 4, EvidenceTier.T2: 3, EvidenceTier.T3: 2, EvidenceTier.T4: 1}
            max_tier = max(tier_order.get(c.tier, 0) for c in usable)
            if max_tier <= 2 or all(c.specificity == "MODEL_LEVEL" for c in usable):
                results.append(ComparisonResult(
                    requirement_item_id=spec.requirement_item_id,
                    result="UNVERIFIABLE",
                    reason="All usable values are T3/T4 or MODEL_LEVEL only",
                    normalised={"required": spec.required_value, "actual": None, "unit": spec.required_unit},
                    conversion_notes=[],
                    evidence_ids=[c.evidence_id for c in usable],
                    tier_used=usable[0].tier if usable else None,
                    specificity_used=usable[0].specificity if usable else None,
                    basis=None,
                    alternates=alternates
                ))
                continue

        superseded = check_supersession(usable)
        if superseded:
            usable = [superseded]

        comparison_results = []
        all_notes = []
        all_evidence = []

        for c in usable:
            norm_val, notes = normalize_unit(c.value, c.unit, spec.required_unit)
            all_notes.extend(notes)
            all_evidence.append(c.evidence_id)

            # Check for unconvertible units
            if any("UNIT_UNCONVERTIBLE" in note for note in notes):
                comparison_results.append(("UNCHECKED", f"UNIT_UNCONVERTIBLE: {c.unit} -> {spec.required_unit}", c))
                continue

            res, reason = apply_operator(spec.required_value, norm_val, spec.operator, spec.tolerance, spec.required_unit)
            comparison_results.append((res, reason, c))

        unique_results = set(r[0] for r in comparison_results)
        if "MATCH" in unique_results and "MISMATCH" in unique_results:
            results.append(ComparisonResult(
                requirement_item_id=spec.requirement_item_id,
                result="CONFLICTING",
                reason="Usable values disagree on requirement satisfaction",
                normalised={"required": spec.required_value, "actual": [c.value for _, _, c in comparison_results], "unit": spec.required_unit},
                conversion_notes=all_notes,
                evidence_ids=all_evidence,
                tier_used=usable[0].tier if usable else None,
                specificity_used=usable[0].specificity if usable else None,
                basis="MEASURED_OR_NAMEPLATE" if any(c.tier in (EvidenceTier.T1, EvidenceTier.T2) for _, _, c in comparison_results) else None,
                alternates=alternates
            ))
            continue

        if "UNVERIFIABLE" in unique_results:
            results.append(ComparisonResult(
                requirement_item_id=spec.requirement_item_id,
                result="UNVERIFIABLE",
                reason="Values unverifiable",
                normalised={"required": spec.required_value, "actual": None, "unit": spec.required_unit},
                conversion_notes=all_notes,
                evidence_ids=all_evidence,
                tier_used=usable[0].tier if usable else None,
                specificity_used=usable[0].specificity if usable else None,
                basis=None,
                alternates=alternates
            ))
            continue

        if "UNCHECKED" in unique_results and len(unique_results) == 1:
            results.append(ComparisonResult(
                requirement_item_id=spec.requirement_item_id,
                result="UNCHECKED",
                reason=comparison_results[0][1],
                normalised={"required": spec.required_value, "actual": comparison_results[0][2].value, "unit": spec.required_unit},
                conversion_notes=all_notes,
                evidence_ids=all_evidence,
                tier_used=usable[0].tier if usable else None,
                specificity_used=usable[0].specificity if usable else None,
                basis="SUPPLIER_CLAIM" if spec.subject_type == "QUOTED_ITEM" else None,
                alternates=alternates
            ))
            continue

        final_result = comparison_results[0][0]
        final_reason = comparison_results[0][1]
        final_c = comparison_results[0][2]

        if spec.subject_type == "QUOTED_ITEM":
            basis = "SUPPLIER_CLAIM"
        elif final_c.tier in (EvidenceTier.T1, EvidenceTier.T2) and final_c.specificity == "UNIT_LEVEL":
            basis = "MEASURED_OR_NAMEPLATE"
        elif final_c.tier in (EvidenceTier.T1, EvidenceTier.T2):
            basis = "DOCUMENTED_UNIT"
        else:
            basis = None

        results.append(ComparisonResult(
            requirement_item_id=spec.requirement_item_id,
            result=final_result,
            reason=final_reason,
            normalised={"required": spec.required_value, "actual": final_c.value, "unit": spec.required_unit},
            conversion_notes=all_notes,
            evidence_ids=all_evidence,
            tier_used=final_c.tier,
            specificity_used=final_c.specificity,
            basis=basis,
            alternates=alternates
        ))

    return results


def compare_specifications_dict(input_data: dict) -> dict:
    """Dict-based interface for MCP tool."""
    subject_type = input_data["subject_type"]
    comparisons = []

    for c in input_data["comparisons"]:
        candidates = []
        for cv in c["candidate_values"]:
            candidates.append(CandidateValue(
                value=cv["value"],
                unit=cv.get("unit"),
                evidence_id=cv["evidence_id"],
                tier=EvidenceTier(cv["tier"]),
                specificity=cv["specificity"],
                verification_status=VerificationStatus(cv["verification_status"])
            ))
        comparisons.append(ComparisonSpec(
            requirement_item_id=c["requirement_item_id"],
            attribute_key=c["attribute_key"],
            operator=c["operator"],
            required_value=c["required_value"],
            required_unit=c.get("required_unit"),
            tolerance=c.get("tolerance"),
            mandatory=c["mandatory"],
            candidate_values=candidates,
            subject_type=subject_type
        ))

    results = compare_specifications(subject_type, comparisons)

    return {
        "results": [
            {
                "requirement_item_id": r.requirement_item_id,
                "result": r.result,
                "reason": r.reason,
                "normalised": r.normalised,
                "conversion_notes": r.conversion_notes,
                "evidence_ids": r.evidence_ids,
                "tier_used": r.tier_used.value if r.tier_used else None,
                "specificity_used": r.specificity_used,
                "basis": r.basis,
                "alternates": r.alternates
            }
            for r in results
        ]
    }
