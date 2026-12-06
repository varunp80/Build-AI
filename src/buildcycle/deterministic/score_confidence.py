"""score_confidence - deterministic confidence scoring per E4 policy."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from buildcycle.models.evidence import ConfidenceInputs, ConfidenceResult
from buildcycle.models.primitives import EvidenceTier, GateId, SourceReliability

TIER_WEIGHT = {
    EvidenceTier.T1: Decimal("1.0"),
    EvidenceTier.T2: Decimal("0.85"),
    EvidenceTier.T3: Decimal("0.40"),
    EvidenceTier.T4: Decimal("0.10"),
}

RELIABILITY_MULTIPLIER = {
    SourceReliability.HIGH: Decimal("1.0"),
    SourceReliability.MEDIUM: Decimal("0.8"),
    SourceReliability.LOW: Decimal("0.5"),
}

FLAG_PENALTY = {
    "LOW": Decimal("0.05"),
    "MEDIUM": Decimal("0.15"),
    "HIGH": Decimal("0.30"),
}

EXPONENTS = {
    "evidence_quality": Decimal("0.35"),
    "completeness": Decimal("0.30"),
    "agreement": Decimal("0.15"),
    "uncertainty": Decimal("0.20"),
}

BANDS = {
    "HIGH_min": Decimal("0.80"),
    "MEDIUM_min": Decimal("0.55"),
}

CAPS = [
    {"id": "MISSING_MANDATORY_ITEM", "max": Decimal("0.49")},
    {"id": "NO_T1_T2_EVIDENCE", "max": Decimal("0.30")},
    {"id": "UNRESOLVED_CONFLICT", "max": Decimal("0.40")},
    {"id": "G1_NO_T1_VERIFICATION", "max": Decimal("0.35")},
    {"id": "G2_NO_UNIT_LEVEL_EVIDENCE", "max": Decimal("0.50")},
]


@dataclass
class ScoredComponents:
    evidence_quality: Decimal
    completeness: Decimal
    agreement: Decimal
    uncertainty: Decimal


def compute_evidence_quality(items: list) -> Decimal:
    """Mean of (tier_weight * reliability) across required items."""
    if not items:
        return Decimal("0")
    total = Decimal("0")
    for item in items:
        # Convert to dict if Pydantic model
        if hasattr(item, 'model_dump'):
            item = item.model_dump()
        if not item.get("mandatory", False):
            continue
        best = item.get("best_evidence")
        if best:
            tier = EvidenceTier(best["tier"])
            reliability = SourceReliability(best["source_reliability"])
            total += TIER_WEIGHT[tier] * RELIABILITY_MULTIPLIER[reliability]
        else:
            total += Decimal("0")
    required_count = sum(1 for i in items if (i.model_dump() if hasattr(i, 'model_dump') else i).get("mandatory", False))
    return total / Decimal(str(required_count)) if required_count > 0 else Decimal("0")


def compute_completeness(items: list) -> Decimal:
    """Checked mandatory items / total mandatory items."""
    mandatory = []
    for i in items:
        if hasattr(i, 'model_dump'):
            i = i.model_dump()
        if i.get("mandatory", False):
            mandatory.append(i)
    if not mandatory:
        return Decimal("1")
    checked = sum(1 for i in mandatory if i.get("checked", False))
    return Decimal(str(checked)) / Decimal(str(len(mandatory)))


def compute_agreement(inputs: ConfidenceInputs) -> Decimal:
    """Agreement score per policy."""
    agreeing = inputs.independent_agreeing_records
    disagreeing = inputs.disagreeing_records
    if agreeing == 0 and disagreeing == 0:
        return Decimal("0")
    if agreeing == 0:
        return Decimal("0")
    total = agreeing + disagreeing
    base = min(Decimal("1"), Decimal(str(agreeing)) / Decimal("2"))
    ratio = Decimal("1") - Decimal(str(disagreeing)) / Decimal(str(total))
    return base * ratio


def compute_uncertainty(flags: list[dict]) -> Decimal:
    """1 - sum of flag penalties."""
    penalty = Decimal("0")
    for f in flags:
        severity = f.get("severity", "LOW")
        penalty += FLAG_PENALTY.get(severity, Decimal("0"))
    result = Decimal("1") - penalty
    return max(Decimal("0"), result)


def apply_caps(score: Decimal, inputs: ConfidenceInputs) -> tuple[Decimal, list[str]]:
    """Apply policy caps and return capped score and list of applied caps."""
    applied = []
    capped = score

    # Convert items to dicts
    items = [i.model_dump() if hasattr(i, 'model_dump') else i for i in inputs.items]

    # MISSING_MANDATORY_ITEM
    if inputs.determination_mode != "STATUS_FAIL":
        mandatory_unchecked = any(i.get("mandatory", False) and not i.get("checked", False) for i in items)
        if mandatory_unchecked:
            capped = min(capped, Decimal("0.49"))
            applied.append("MISSING_MANDATORY_ITEM")

    # NO_T1_T2_EVIDENCE
    has_t1_t2 = any(
        i.get("best_evidence") and i["best_evidence"]["tier"] in ("T1", "T2")
        for i in items
    )
    if not has_t1_t2:
        capped = min(capped, Decimal("0.30"))
        applied.append("NO_T1_T2_EVIDENCE")

    # UNRESOLVED_CONFLICT
    if inputs.unresolved_conflict:
        capped = min(capped, Decimal("0.40"))
        applied.append("UNRESOLVED_CONFLICT")

    # G1_NO_T1_VERIFICATION
    if inputs.gate_id == GateId.G1_AVAILABILITY and not inputs.has_t1_verification:
        capped = min(capped, Decimal("0.35"))
        applied.append("G1_NO_T1_VERIFICATION")

    # G2_NO_UNIT_LEVEL_EVIDENCE
    if inputs.gate_id == GateId.G2_TECHNICAL and not inputs.has_unit_level_evidence:
        capped = min(capped, Decimal("0.50"))
        applied.append("G2_NO_UNIT_LEVEL_EVIDENCE")

    return capped, applied


def score_gate(inputs: ConfidenceInputs) -> ConfidenceResult:
    """Score a single gate."""
    if inputs.agent_failed:
        return ConfidenceResult(
            gate_id=inputs.gate_id,
            score=None,
            band="NOT_COMPUTED",
            components={},
            caps_applied=["AGENT_FAILED"],
            drivers=["Agent failed or unavailable"],
            calibration_status="UNCALIBRATED",
            score_source="QUALITATIVE_FALLBACK"
        )

    eq = compute_evidence_quality(inputs.items)
    comp = compute_completeness(inputs.items)
    agr = compute_agreement(inputs)
    unc = compute_uncertainty(inputs.technical_uncertainty_flags)

    components = ScoredComponents(
        evidence_quality=eq,
        completeness=comp,
        agreement=agr,
        uncertainty=unc
    )

    # Weighted geometric mean
    if eq == 0 or comp == 0 or unc == 0:
        raw_score = Decimal("0")
    else:
        raw_score = (
            eq ** EXPONENTS["evidence_quality"] *
            comp ** EXPONENTS["completeness"] *
            agr ** EXPONENTS["agreement"] *
            unc ** EXPONENTS["uncertainty"]
        )

    capped_score, caps = apply_caps(raw_score, inputs)

    # Determine band
    if capped_score >= BANDS["HIGH_min"]:
        band = "HIGH"
    elif capped_score >= BANDS["MEDIUM_min"]:
        band = "MEDIUM"
    else:
        band = "LOW"

    drivers = []
    if eq < Decimal("0.5"):
        drivers.append("Low evidence quality")
    if comp < Decimal("0.8"):
        drivers.append("Incomplete mandatory items")
    if agr < Decimal("0.8"):
        drivers.append("Low cross-source agreement")
    if unc < Decimal("0.7"):
        drivers.append("High uncertainty flags")
    if not drivers:
        drivers.append("Strong evidence across all components")

    return ConfidenceResult(
        gate_id=inputs.gate_id,
        score=float(capped_score),
        band=band,
        components={
            "evidence_quality": float(eq),
            "completeness": float(comp),
            "agreement": float(agr),
            "uncertainty": float(unc),
        },
        caps_applied=caps,
        drivers=drivers,
        calibration_status="UNCALIBRATED",
        score_source="SCORER_TOOL"
    )


def score_decision(dimension_results: list[ConfidenceResult]) -> dict:
    """Compute decision confidence as minimum of dependent dimensions."""
    if not dimension_results:
        return {"score": None, "band": "NOT_COMPUTED", "bounded_by": "NO_DIMENSIONS"}

    valid_scores = [r for r in dimension_results if r.score is not None]
    if not valid_scores:
        return {"score": None, "band": "NOT_COMPUTED", "bounded_by": "ALL_NULL"}

    min_result = min(valid_scores, key=lambda r: r.score)
    return {
        "score": min_result.score,
        "band": min_result.band,
        "bounded_by": min_result.gate_id.value
    }


def score_confidence(input_data: dict) -> dict:
    """Main entry point for confidence scoring."""
    mode = input_data["mode"]

    if mode == "GATE":
        gate_inputs = []
        for gi in input_data["gate_inputs"]:
            gate_inputs.append(ConfidenceInputs(**gi))

        results = [score_gate(gi) for gi in gate_inputs]
        return {"results": [r.model_dump() for r in results]}

    elif mode == "DECISION":
        dimension_results = []
        for dr in input_data["dimension_results"]:
            dimension_results.append(ConfidenceResult(**dr))

        decision = score_decision(dimension_results)
        return {"decision": decision}

    else:
        return {"error": "Invalid mode"}
