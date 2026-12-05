"""Ranker - lexicographic ranking of options per Part 2 Section 10."""
from __future__ import annotations

from dataclasses import dataclass

from buildcycle.models.evidence import OptionAssessment
from buildcycle.models.primitives import GateId, GateStatus


@dataclass
class RankedOption:
    option: OptionAssessment
    tier_rank: int  # 0=CLEARED, 1=CONDITIONAL, 2=ELIMINATED
    schedule_met: bool
    priority: str  # SCHEDULE or COST
    residual_risk_count: int


def compute_tier(option: OptionAssessment) -> str:
    """Compute option tier per Part 6 G0 A1."""
    dims = option.dimensions
    applicable_gates = [k for k, v in dims.items() if v.status != GateStatus.NOT_APPLICABLE]

    # Check for any FAIL
    has_fail = any(dims[g].status == GateStatus.FAIL for g in applicable_gates)
    commercial = dims.get(GateId.C_COMMERCIAL.value)
    commercial_fail = commercial and commercial.status == GateStatus.FAIL

    if has_fail or commercial_fail:
        return "ELIMINATED"

    # Check for UNRESOLVED
    has_unresolved = any(dims[g].status == GateStatus.UNRESOLVED for g in applicable_gates)
    if has_unresolved:
        return "CONDITIONAL"

    return "CLEARED"


def rank_options(options: list[OptionAssessment], priority: str = "SCHEDULE") -> list[OptionAssessment]:
    """Rank options lexicographically per Section 10."""
    ranked = []

    for opt in options:
        tier = compute_tier(opt)
        dims = opt.dimensions

        if tier == "CLEARED":
            tier_rank = 0
        elif tier == "CONDITIONAL":
            tier_rank = 1
        else:
            tier_rank = 2

        # Schedule met
        commercial = dims.get(GateId.C_COMMERCIAL.value)
        schedule_met = False
        if commercial and commercial.confidence:
            outputs = opt.cost_schedule.outputs if opt.cost_schedule else {}
            margin = outputs.get("schedule_margin_weeks")
            schedule_met = margin is not None and margin >= 0

        # Residual risk count
        unresolved_count = sum(1 for g in dims if dims[g].status == GateStatus.UNRESOLVED)

        ranked.append(RankedOption(
            option=opt,
            tier_rank=tier_rank,
            schedule_met=schedule_met,
            priority=priority,
            residual_risk_count=unresolved_count
        ))

    # Sort: tier_rank, then schedule_met (True first), then priority, then residual_risk_count
    ranked.sort(key=lambda r: (
        r.tier_rank,
        not r.schedule_met,
        r.priority != "SCHEDULE",  # SCHEDULE priority first
        r.residual_risk_count
    ))

    return [r.option for r in ranked]


def get_lowest_cost_option(options: list[OptionAssessment]) -> OptionAssessment | None:
    """Find the lowest cost option (even if not recommended)."""
    costed = []
    for opt in options:
        if opt.cost_schedule and opt.cost_schedule.outputs.get("total_cost") is not None:
            costed.append((opt.cost_schedule.outputs["total_cost"], opt))
        elif opt.cost_schedule and opt.cost_schedule.outputs.get("known_subtotal") is not None:
            costed.append((opt.cost_schedule.outputs["known_subtotal"], opt))

    if not costed:
        return None

    costed.sort(key=lambda x: x[0])
    return costed[0][1]
