"""Option Builder - creates option vectors and applies NOT_APPLICABLE reason codes."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from buildcycle.models.evidence import DimensionAssessment
from buildcycle.models.primitives import (
    AssessmentState,
    EquipmentId,
    GateId,
    GateStatus,
    OptionType,
    ProjectId,
    SupplierId,
)

NOT_APPLICABLE_REASONS = {
    (OptionType.PROCURE_NEW, GateId.G1_AVAILABILITY): "NEW_EQUIPMENT_NOT_YET_EXISTING_AS_ASSET",
    (OptionType.PROCURE_NEW, GateId.G3_CONDITION): "NEW_EQUIPMENT_FACTORY_CONDITION",
    (OptionType.PROCURE_NEW, GateId.G4_AUTHORIZATION): "NEW_PURCHASE_NO_TRANSFER",
    (OptionType.REUSE, GateId.G4_AUTHORIZATION): "NO_CHANGE_OF_OWNER_CUSTODY_OR_PROJECT",
}


@dataclass
class OptionCandidate:
    option_id: str
    option_type: OptionType
    equipment_id: Optional[EquipmentId]
    project_id: ProjectId
    supplier_id: Optional[SupplierId]


def build_option_candidates(
    candidates: list[dict],
    procurement_options: list[dict],
    receiving_project_id: ProjectId
) -> list[OptionCandidate]:
    """Build option candidates from discovery and procurement results."""
    options = []

    # Reuse/Transfer/Refurbish options from discovered candidates
    for c in candidates:
        eq_id = c.get("equipment_id")
        if not eq_id:
            continue

        # TRANSFER_AND_REUSE (default for cross-project)
        options.append(OptionCandidate(
            option_id=f"OPT-{eq_id}-TRANSFER",
            option_type=OptionType.TRANSFER_AND_REUSE,
            equipment_id=eq_id,
            project_id=receiving_project_id,
            supplier_id=None
        ))

        # REFURBISH_AND_REUSE if condition suggests it
        readiness = c.get("readiness_classification")
        if readiness in ("REQUIRES_REFURBISHMENT", "REQUIRES_INSPECTION"):
            options.append(OptionCandidate(
                option_id=f"OPT-{eq_id}-REFURBISH",
                option_type=OptionType.REFURBISH_AND_REUSE,
                equipment_id=eq_id,
                project_id=receiving_project_id,
                supplier_id=None
            ))

        # REUSE if same project
        if c.get("recorded_project_id") == receiving_project_id:
            options.append(OptionCandidate(
                option_id=f"OPT-{eq_id}-REUSE",
                option_type=OptionType.REUSE,
                equipment_id=eq_id,
                project_id=receiving_project_id,
                supplier_id=None
            ))

    # PROCURE_NEW options from quotations
    for p in procurement_options:
        quo_id = p.get("quotation_id")
        if quo_id:
            options.append(OptionCandidate(
                option_id=f"OPT-{quo_id}-NEW",
                option_type=OptionType.PROCURE_NEW,
                equipment_id=None,
                project_id=receiving_project_id,
                supplier_id=p.get("supplier_id")
            ))

    return options


def apply_not_applicable(
    option: OptionCandidate,
    gate: GateId,
    ownership_no_change: bool = False
) -> tuple[GateStatus, str, AssessmentState]:
    """Determine if a gate is NOT_APPLICABLE for this option."""
    key = (option.option_type, gate)
    if key in NOT_APPLICABLE_REASONS:
        if gate == GateId.G4_AUTHORIZATION and option.option_type == OptionType.REUSE:
            if not ownership_no_change:
                return GateStatus.UNRESOLVED, "", AssessmentState.COMPLETED
        return GateStatus.NOT_APPLICABLE, NOT_APPLICABLE_REASONS[key], AssessmentState.COMPLETED
    return GateStatus.UNRESOLVED, "", AssessmentState.COMPLETED


def create_dimension_assessment(
    status: GateStatus,
    assessment_state: AssessmentState,
    reason_code: str = "",
    confidence: Any = None,
    evidence_ids: list[str] = None,
    key_findings: list[str] = None,
    missing_items: list[str] = None
) -> DimensionAssessment:
    """Create a DimensionAssessment with proper NOT_APPLICABLE handling."""
    return DimensionAssessment(
        status=status,
        assessment_state=assessment_state,
        reason_code=reason_code if status == GateStatus.NOT_APPLICABLE else None,
        confidence=confidence,
        evidence_ids=evidence_ids or [],
        key_findings=key_findings or [],
        missing_items=missing_items or []
    )


def create_empty_dimensions() -> dict:
    """Create empty dimension assessments for all five dimensions."""
    return {
        GateId.G1_AVAILABILITY.value: create_dimension_assessment(
            GateStatus.UNRESOLVED, AssessmentState.COMPLETED
        ),
        GateId.G2_TECHNICAL.value: create_dimension_assessment(
            GateStatus.UNRESOLVED, AssessmentState.COMPLETED
        ),
        GateId.G3_CONDITION.value: create_dimension_assessment(
            GateStatus.UNRESOLVED, AssessmentState.COMPLETED
        ),
        GateId.G4_AUTHORIZATION.value: create_dimension_assessment(
            GateStatus.UNRESOLVED, AssessmentState.COMPLETED
        ),
        GateId.C_COMMERCIAL.value: create_dimension_assessment(
            GateStatus.UNRESOLVED, AssessmentState.COMPLETED
        ),
    }
