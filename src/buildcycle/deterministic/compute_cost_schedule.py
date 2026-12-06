"""compute_cost_schedule - deterministic cost and schedule calculator."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from buildcycle.models.primitives import EpistemicStatus


@dataclass
class CostItem:
    name: str
    category: str
    amount: Decimal | None
    currency: str
    epistemic_status: EpistemicStatus
    evidence_ids: list[str]
    required: bool = True


@dataclass
class FreightCalc:
    weight_tonnes: float
    distance_km: float
    rate_per_tonne_km: float
    epistemic_status: EpistemicStatus


@dataclass
class ScheduleStep:
    step_id: str
    name: str
    duration: dict | None  # {"value": float, "unit": "DAYS"|"WEEKS"}
    depends_on: list[str]
    epistemic_status: EpistemicStatus
    evidence_ids: list[str]


@dataclass
class FxRate:
    from_curr: str
    to_curr: str
    rate: Decimal
    source: str
    as_of: date


class CostScheduleCalculator:
    def __init__(self):
        self.epistemic_order = {
            EpistemicStatus.OBSERVED: 0,
            EpistemicStatus.EXTRACTED: 1,
            EpistemicStatus.INFERRED: 2,
            EpistemicStatus.ESTIMATED: 3,
            EpistemicStatus.ASSUMED: 4,
        }

    def compute(self, input_data: dict) -> dict:
        mode = input_data["mode"]
        option_id = input_data["option_id"]
        option_type = input_data.get("option_type")
        as_of_date = date.fromisoformat(input_data["as_of_date"])
        currency = input_data.get("currency", "USD")
        fx_rates = self._parse_fx_rates(input_data.get("fx_rates", []))
        cost_items = self._parse_cost_items(input_data.get("cost_items", []))
        freight_calc = self._parse_freight(input_data.get("freight_calc"))
        schedule_steps = self._parse_schedule_steps(input_data.get("schedule_steps", []))
        required_on_site = input_data.get("required_on_site_date")
        decision_by = input_data.get("decision_by_date")
        budget_limit = input_data.get("budget_limit")
        cost_of_waiting = input_data.get("cost_of_waiting_per_week")
        baseline_id = input_data.get("baseline_computation_id")

        pending = []
        total_cost = None
        cost_breakdown = {}
        output_status_basis = {"total_cost": None, "earliest_on_site_date": None}

        # Currency conversion
        converted_items = []
        for item in cost_items:
            if item.amount is None:
                if item.required:
                    pending.append(f"cost_item:{item.name}:amount_missing")
                continue

            if item.currency != currency:
                rate = self._get_fx_rate(fx_rates, item.currency, currency)
                if rate is None:
                    pending.append(f"cost_item:{item.name}:fx_rate_missing")
                    continue
                converted_amount = item.amount * rate
            else:
                converted_amount = item.amount

            converted_items.append((item, converted_amount))
            cost_breakdown[item.name] = {
                "amount": float(converted_amount),
                "currency": currency,
                "epistemic_status": item.epistemic_status.value,
                "original_currency": item.currency,
                "original_amount": float(item.amount) if item.amount else None
            }

        # Freight calculation
        freight_amount = None
        if freight_calc:
            if all(v is not None for v in [freight_calc.weight_tonnes, freight_calc.distance_km, freight_calc.rate_per_tonne_km]):
                freight_amount = Decimal(str(freight_calc.weight_tonnes)) * Decimal(str(freight_calc.distance_km)) * Decimal(str(freight_calc.rate_per_tonne_km))
                cost_breakdown["freight"] = {
                    "amount": float(freight_amount),
                    "currency": currency,
                    "epistemic_status": freight_calc.epistemic_status.value
                }
            else:
                pending.append("freight:incomplete_inputs")

        # Sum costs
        if converted_items or freight_amount is not None:
            total = sum(amt for _, amt in converted_items)
            if freight_amount:
                total += freight_amount
            total_cost = total

            # Determine weakest epistemic status for total_cost
            statuses = [item.epistemic_status for item, _ in converted_items]
            if freight_amount:
                statuses.append(freight_calc.epistemic_status)
            weakest = max(statuses, key=lambda s: self.epistemic_order[s])
            output_status_basis["total_cost"] = weakest.value
        else:
            output_status_basis["total_cost"] = EpistemicStatus.ASSUMED.value

        # Schedule computation
        earliest_on_site = None
        duration_weeks = None
        schedule_margin = None

        if schedule_steps:
            step_map = {s.step_id: s for s in schedule_steps}
            # Check for cycles
            if self._has_cycle(schedule_steps):
                return self._error_result(option_id, "VALIDATION_ERROR", "Cycle detected in schedule steps")

            # Topological sort for critical path
            earliest_start = self._compute_critical_path(schedule_steps, as_of_date)

            if all(s.duration is not None for s in schedule_steps):
                max_end = max(earliest_start[s.step_id] + self._duration_to_days(s.duration) for s in schedule_steps)
                earliest_on_site = as_of_date + timedelta(days=max_end)
                duration_weeks = max_end / 7.0
                output_status_basis["earliest_on_site_date"] = max(
                    (s.epistemic_status for s in schedule_steps),
                    key=lambda s: self.epistemic_order[s]
                ).value
            else:
                pending.append("schedule:missing_durations")
                output_status_basis["earliest_on_site_date"] = EpistemicStatus.ASSUMED.value

        # Schedule margin
        if required_on_site and earliest_on_site:
            req_date = date.fromisoformat(required_on_site)
            margin_days = (req_date - earliest_on_site).days
            schedule_margin = margin_days / 7.0

        # Budget check
        budget_fail = False
        if budget_limit is not None and total_cost is not None:
            if total_cost > Decimal(str(budget_limit)):
                budget_fail = True

        status = "COMPLETE"
        if pending:
            status = "PARTIAL"
            total_cost = None if any("amount_missing" in p or "fx_rate_missing" in p for p in pending) else total_cost
            earliest_on_site = None if any("missing_durations" in p for p in pending) else earliest_on_site

        # Delta vs baseline (placeholder - would need baseline data)
        delta = None
        if baseline_id:
            delta = {"cost": {"value": 0, "basis": "known_subtotal", "baseline_incomplete": True}}

        return {
            "computation_id": f"CS-{option_id}",
            "option_id": option_id,
            "status": status,
            "inputs": [
                {
                    "name": item.name,
                    "value": float(item.amount) if item.amount else None,
                    "unit": currency,
                    "epistemic_status": item.epistemic_status.value,
                    "evidence_ids": item.evidence_ids
                }
                for item, _ in converted_items
            ] + ([{
                "name": "freight",
                "value": float(freight_amount) if freight_amount else None,
                "unit": currency,
                "epistemic_status": freight_calc.epistemic_status.value if freight_calc else None,
                "evidence_ids": []
            }] if freight_amount else []),
            "outputs": {
                "total_cost": float(total_cost) if total_cost else None,
                "currency": currency,
                "cost_breakdown": cost_breakdown,
                "earliest_on_site_date": earliest_on_site.isoformat() if earliest_on_site else None,
                "duration_weeks": duration_weeks,
                "schedule_margin_weeks": schedule_margin,
                "cost_of_waiting_per_week": cost_of_waiting,
                "output_status_basis": output_status_basis,
                "delta_vs_baseline": delta
            },
            "pending_items": pending
        }

    def _parse_fx_rates(self, rates: list) -> list[FxRate]:
        parsed = []
        for r in rates:
            parsed.append(FxRate(
                from_curr=r["from"],
                to_curr=r["to"],
                rate=Decimal(str(r["rate"])),
                source=r["source"],
                as_of=date.fromisoformat(r["as_of"])
            ))
        return parsed

    def _parse_cost_items(self, items: list) -> list[CostItem]:
        parsed = []
        for i in items:
            amount = None
            if i.get("amount") is not None:
                amount = Decimal(str(i["amount"]))
            parsed.append(CostItem(
                name=i["name"],
                category=i["category"],
                amount=amount,
                currency=i["currency"],
                epistemic_status=EpistemicStatus(i["epistemic_status"]),
                evidence_ids=i.get("evidence_ids", []),
                required=i.get("required", True)
            ))
        return parsed

    def _parse_freight(self, data: dict | None) -> FreightCalc | None:
        if not data:
            return None
        return FreightCalc(
            weight_tonnes=data["weight_tonnes"],
            distance_km=data["distance_km"],
            rate_per_tonne_km=data["rate_per_tonne_km"],
            epistemic_status=EpistemicStatus(data["epistemic_status"])
        )

    def _parse_schedule_steps(self, steps: list) -> list[ScheduleStep]:
        parsed = []
        for s in steps:
            dur = s.get("duration")
            parsed.append(ScheduleStep(
                step_id=s["step_id"],
                name=s["name"],
                duration=dur,
                depends_on=s.get("depends_on", []),
                epistemic_status=EpistemicStatus(s["epistemic_status"]),
                evidence_ids=s.get("evidence_ids", [])
            ))
        return parsed

    def _get_fx_rate(self, rates: list[FxRate], from_curr: str, to_curr: str) -> Decimal | None:
        for r in rates:
            if r.from_curr == from_curr and r.to_curr == to_curr:
                return r.rate
        # Try inverse
        for r in rates:
            if r.from_curr == to_curr and r.to_curr == from_curr:
                return Decimal("1") / r.rate
        return None

    def _has_cycle(self, steps: list[ScheduleStep]) -> bool:
        visited = set()
        rec_stack = set()

        def dfs(step_id: str) -> bool:
            if step_id in rec_stack:
                return True
            if step_id in visited:
                return False
            visited.add(step_id)
            rec_stack.add(step_id)
            for dep in next(s.depends_on for s in steps if s.step_id == step_id):
                if dfs(dep):
                    return True
            rec_stack.remove(step_id)
            return False

        for s in steps:
            if dfs(s.step_id):
                return True
        return False

    def _duration_to_days(self, duration: dict) -> int:
        value = duration["value"]
        unit = duration["unit"]
        if unit == "WEEKS":
            return int(value * 7)
        return int(value)

    def _compute_critical_path(self, steps: list[ScheduleStep], as_of: date) -> dict:
        step_map = {s.step_id: s for s in steps}
        earliest = {}

        def get_earliest(step_id: str) -> int:
            if step_id in earliest:
                return earliest[step_id]
            step = step_map[step_id]
            if not step.depends_on:
                earliest[step_id] = 0
            else:
                earliest[step_id] = max(get_earliest(dep) + self._duration_to_days(step_map[dep].duration) for dep in step.depends_on)
            return earliest[step_id]

        for s in steps:
            get_earliest(s.step_id)
        return earliest

    def _error_result(self, option_id: str, error_code: str, message: str) -> dict:
        return {
            "computation_id": f"CS-{option_id}",
            "option_id": option_id,
            "status": "FAILED",
            "inputs": [],
            "outputs": {},
            "pending_items": [message]
        }


def compute_cost_schedule(input_data: dict) -> dict:
    calc = CostScheduleCalculator()
    return calc.compute(input_data)
