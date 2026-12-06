"""Agent 5: Procurement & Bid Intelligence.

Extracts, normalises and levels supplier quotations.  It analyses the
procurement side only: it never compares procurement with reuse, never
recommends a decision, and never fabricates prices, lead times, taxes, freight
or exchange rates.  All arithmetic goes through ``compute_cost_schedule``.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, not_checked_item
from buildcycle.contracts.models import AgentRequest
from buildcycle.store.memory import parse_date

_COMMERCIAL_CATEGORIES = {
    "FREIGHT": "FREIGHT",
    "HANDLING": "HANDLING",
    "INSTALLATION": "INSTALLATION",
    "COMMISSIONING": "TESTING",
    "TESTING": "TESTING",
    "TAXES_DUTIES": "TAXES_DUTIES",
    "INSURANCE": "INSURANCE",
    "SPARES": "OTHER",
    "TRAINING": "OTHER",
    "DOCUMENTATION": "OTHER",
    "WARRANTY": "OTHER",
    "OTHER": "OTHER",
}


async def run_analyse_procurement(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    constraints = req.constraints.model_dump() if req.constraints else {}
    as_of = parse_date(constraints.get("as_of_date")) or date.today()
    currency = constraints.get("target_currency") or constraints.get("currency")
    fx_rates = list(constraints.get("fx_rates") or [])
    decision_by = parse_date(constraints.get("decision_by_date"))

    errors: list[dict[str, Any]] = []
    quotations, suppliers = await _load_quotations(req, tool_ctx, errors)

    normalised_quotes: list[dict[str, Any]] = []
    quoted_delivery: list[dict[str, Any]] = []
    offered_specs: list[dict[str, Any]] = []
    commercial_risks: list[str] = []
    missing_details: list[str] = []
    scope_gaps: list[dict[str, Any]] = []
    supplier_summary: list[dict[str, Any]] = []
    predicate_lead_times: list[dict[str, Any]] = []
    evidence_all: list[str] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []

    if not quotations:
        missing_details.append("No supplier quotations exist for this requirement; no market prices were assumed.")
        missing_information = [
            {
                "item": "Supplier quotation(s) for the requirement",
                "needed_for": "C_COMMERCIAL",
                "suggested_source": "PROCUREMENT_LEAD",
            }
        ]
        handoffs = [
            {
                "reason_code": "QUOTATION_GAP",
                "suggested_role": "PROCUREMENT_LEAD",
                "suggested_agent": None,
                "question": "No supplier quotations are stored for this requirement; obtain and ingest priced quotes.",
                "evidence_ids": [],
            }
        ]
        return agent_result(
            req,
            status="COMPLETE",
            gate_findings=[_commercial_gate([], [], [], [], [])],
            payload={
                "normalised_quotes": [],
                "level_matrix": {"common_scope_items": [], "quotations": {}},
                "scope_gaps": [],
                "quoted_delivery": [],
                "predicted_lead_time": None,
                "supplier_evidence_summary": [],
                "commercial_risks": [],
                "offered_equipment_specs": [],
                "missing_quotation_details": missing_details,
            },
            handoff_suggestions=handoffs,
            missing_information=missing_information,
            errors=errors,
            run_notes="No quotations available; accepted as COMPLETE with explicit missing information. No figures estimated.",
        )

    # Build per-quote cost items.
    quote_costs: dict[str, dict[str, Any]] = {}
    for quote in quotations:
        qid = quote.get("quotation_id") or "UNKNOWN"
        quote_currency = quote.get("currency") or currency
        cost_items = _cost_items(quote)
        try:
            result = await tool_ctx.call(
                "compute_cost_schedule",
                {
                    "mode": "NORMALISE_QUOTE",
                    "option_id": qid,
                    "as_of_date": as_of.isoformat(),
                    "currency": currency,
                    "fx_rates": fx_rates,
                    "cost_items": cost_items,
                    "cost_of_waiting_per_week": constraints.get("cost_of_waiting_per_week"),
                },
            )
            quote_costs[qid] = result
        except Exception as exc:  # noqa: BLE001 - figure becomes PENDING
            errors.append(_tool_error("compute_cost_schedule", exc))
            quote_costs[qid] = {"status": "FAILED", "outputs": {"total_cost": None}, "pending_items": [str(exc)]}

        outputs = quote_costs[qid].get("outputs") or {}
        comparable = quote_costs[qid].get("status") == "COMPLETE"
        normalised_quotes.append(
            {
                "quotation_id": qid,
                "currency": quote_currency or "UNKNOWN",
                "normalisation_inputs": _normalisation_inputs(cost_items),
                "computation_id": quote_costs[qid].get("computation_id"),
                "comparable": comparable,
            }
        )
        evidence_all.extend(_evidence_ids(quote))
        for item in cost_items:
            evidence_all.extend(item.get("evidence_ids") or [])

        delivery = _delivery(quote)
        if delivery:
            quoted_delivery.append(delivery)
            evidence_all.extend(delivery.get("evidence_ids") or [])
        else:
            missing_details.append(f"Quotation {qid} has no quoted delivery commitment.")

        spec = _offered_spec(quote, data_origin=req.data_origin.value if hasattr(req.data_origin, "value") else str(req.data_origin))
        if spec is not None:
            offered_specs.append(spec)
            evidence_all.extend(eid for e in spec["attributes"] for eid in e["attr"].get("evidence_ids", []))

        predicted = _predicted_lead_time(quote)
        if predicted is not None:
            predicate_lead_times.append(predicted)
            evidence_all.extend(predicted.get("basis_evidence_ids") or [])

        risks = _commercial_risks(quote, decision_by, as_of)
        for risk in risks:
            if risk not in commercial_risks:
                commercial_risks.append(risk)
        gaps = _quote_scope_gaps(quote)
        scope_gaps.extend(gaps)

        if quote.get("validity_until"):
            checked.append(check_item(f"CHK-{qid}-VALIDITY", "Quotation validity recorded"))
        else:
            not_checked.append(
                not_checked_item(f"CHK-{qid}-VALIDITY", "Quotation validity recorded", "MISSING_DOCUMENT", "VALIDITY_PERIOD")
            )
            confidence_items.append(confidence_item(f"CHK-{qid}-VALIDITY", True, checked=False))

    # Level across the common scope.
    level_matrix, cross_gaps = _level_matrix(quotations)
    for gap in cross_gaps:
        if not any(g["quotation_id"] == gap["quotation_id"] and g["scope_item"] == gap["scope_item"] for g in scope_gaps):
            scope_gaps.append(gap)

    # Supplier evidence: only what is stored.
    supplier_ids = _dedupe(list(req.supplier_ids) + [q.get("supplier_id") for q in quotations if q.get("supplier_id")])
    for supplier_id in supplier_ids:
        record = suppliers.get(supplier_id) or await _get_supplier(tool_ctx, supplier_id, errors)
        summary = _supplier_summary(supplier_id, record)
        supplier_summary.append(summary)
        evidence_all.extend(summary.get("evidence_ids") or [])
        if not any(summary["evidence"].values()):
            commercial_risks.append(f"Supplier {supplier_id} has no stored certifications, references or prior performance evidence.")

    # One evidence-based lead time at most, never implied from a quote.
    predicted_lead_time = None
    if predicate_lead_times:
        values = [p["value"] for p in predicate_lead_times if p.get("value") is not None]
        if values:
            predicted_lead_time = {
                "value": round(sum(values) / len(values), 2),
                "unit": "WEEKS",
                "basis_evidence_ids": sorted({eid for p in predicate_lead_times for eid in p.get("basis_evidence_ids", [])}),
                "null_reason": None,
            }
    if predicted_lead_time is None:
        predicted_lead_time = {
            "value": None,
            "unit": "WEEKS",
            "basis_evidence_ids": [],
            "null_reason": "no documented delivery history in the store",
        }

    if any(q.get("currency") and currency and q.get("currency") != currency for q in quotations) and not fx_rates:
        commercial_risks.append("Quotations use different currencies and no FX rate was supplied; totals may be PENDING.")
    if currency and fx_rates:
        for rate in fx_rates:
            if not rate.get("source") or not rate.get("as_of"):
                commercial_risks.append("An FX rate is missing its source or date and must not be used.")
    if any(c["status"] != "COMPLETE" for c in quote_costs.values()):
        commercial_risks.append("One or more quotation totals are PENDING due to missing priced inputs.")

    gate = _commercial_gate(quotations, normalised_quotes, checked, not_checked, confidence_items)
    status = "COMPLETE" if not errors and not scope_gaps else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={
            "normalised_quotes": normalised_quotes,
            "level_matrix": level_matrix,
            "scope_gaps": scope_gaps,
            "quoted_delivery": quoted_delivery,
            "predicted_lead_time": predicted_lead_time,
            "supplier_evidence_summary": supplier_summary,
            "commercial_risks": _dedupe(commercial_risks + missing_details),
            "offered_equipment_specs": offered_specs,
            "missing_quotation_details": _dedupe(missing_details),
        },
        handoff_suggestions=_procurement_handoffs(scope_gaps, commercial_risks, quotations),
        missing_information=_missing_information(missing_details, scope_gaps),
        confidence_inputs=_confidence_inputs(normalised_quotes, checked, not_checked, confidence_items),
        errors=errors,
        run_notes=(
            f"Analysed {len(quotations)} quotation(s). Totals come only from compute_cost_schedule; "
            "quoted delivery is kept separate from any evidence-based lead time. No procurement-vs-reuse comparison."
        ),
    )


async def _load_quotations(req: AgentRequest, tool_ctx, errors: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    quotations: list[dict[str, Any]] = []
    suppliers: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()

    for quotation_id in req.quotation_ids:
        record = await _get(tool_ctx, "SupplierQuotation", quotation_id, errors)
        if record and quotation_id not in seen:
            quotations.append(record)
            seen.add(quotation_id)

    for supplier_id in req.supplier_ids:
        try:
            resp = await tool_ctx.call(
                "search_records", {"entity_type": "SupplierQuotation", "filters": {"supplier_id": supplier_id}, "limit": 100}
            )
            for record in resp.get("records", []):
                qid = record.get("quotation_id")
                if qid and qid not in seen:
                    quotations.append(record)
                    seen.add(qid)
        except Exception as exc:  # noqa: BLE001
            errors.append(_tool_error("search_records(SupplierQuotation)", exc))

    # Deterministic fixtures may pass quotations inline.
    for record in req.constraints.model_extra.get("quotations", []) if req.constraints.model_extra else []:
        qid = record.get("quotation_id")
        if qid and qid not in seen:
            quotations.append(record)
            seen.add(qid)
    return quotations, suppliers


async def _get(tool_ctx, entity_type: str, entity_id: str, errors: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        resp = await tool_ctx.call("get_record", {"entity_type": entity_type, "entity_id": entity_id})
        return resp.get("record") or {}
    except Exception as exc:  # noqa: BLE001
        if "unknown" not in str(exc).lower():
            errors.append(_tool_error(f"get_record({entity_type})", exc))
        return {}


async def _get_supplier(tool_ctx, supplier_id: str, errors: list[dict[str, Any]]) -> dict[str, Any]:
    return await _get(tool_ctx, "Supplier", supplier_id, errors)


def _cost_items(quote: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    quote_currency = quote.get("currency") or "USD"
    for line in quote.get("line_items") or []:
        quantity = line.get("quantity")
        unit_price = line.get("unit_price")
        amount = None
        if isinstance(quantity, (int, float)) and isinstance(unit_price, (int, float)):
            amount = float(quantity) * float(unit_price)
        items.append(
            {
                "name": line.get("description") or line.get("name") or "line item",
                "category": line.get("category") or "EQUIPMENT",
                "amount": amount,
                "currency": line.get("currency") or quote_currency,
                "epistemic_status": line.get("epistemic_status") or "EXTRACTED",
                "evidence_ids": line.get("evidence_ids") or _evidence_ids(quote),
                "required": bool(line.get("required", True)),
            }
        )
    terms = quote.get("commercial_terms") or {}
    for key, category in _COMMERCIAL_CATEGORIES.items():
        aliases = [key.lower(), key]
        if key == "TAXES_DUTIES":
            aliases = ["taxes_duties", "taxes", "tax", "duties", "duty", "TAXES", "TAXES_DUTIES"]
        term = next((terms.get(alias) for alias in aliases if terms.get(alias) is not None), None)
        if isinstance(term, dict):
            amount = term.get("amount")
            licensing = term.get("included")
            if amount is None and licensing is False:
                continue
            items.append(
                {
                    "name": key.replace("_", " ").title(),
                    "category": category,
                    "amount": amount,
                    "currency": term.get("currency") or quote_currency,
                    "epistemic_status": term.get("epistemic_status") or "EXTRACTED",
                    "evidence_ids": term.get("evidence_ids") or _evidence_ids(quote),
                    "required": bool(term.get("required", amount is None)),
                }
            )
    return items


def _normalisation_inputs(cost_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "name": item["name"],
            "category": item["category"],
            "value": item["amount"],
            "unit": item["currency"],
            "epistemic_status": item["epistemic_status"],
            "evidence_ids": item.get("evidence_ids", []),
        }
        for item in cost_items
    ]


def _delivery(quote: dict[str, Any]) -> dict[str, Any] | None:
    raw = quote.get("delivery") or quote.get("quoted_delivery")
    if not raw:
        return None
    if isinstance(raw, str):
        raw = {"description": raw}
    quoted = {
        "value": raw.get("value") or raw.get("weeks"),
        "unit": raw.get("unit") or ("WEEKS" if raw.get("weeks") else None),
        "starting_event": raw.get("starting_event") or raw.get("basis"),
        "as_written": raw.get("as_written") or raw.get("description"),
        "evidence_ids": raw.get("evidence_ids") or _evidence_ids(quote),
    }
    return {
        "delivery_schedule_id": raw.get("delivery_schedule_id") or f"DEL-{quote.get('quotation_id', 'Q')}",
        "quotation_id": quote.get("quotation_id"),
        "quoted_delivery": quoted,
        "milestones": raw.get("milestones") or [],
        "dependencies_flagged": raw.get("dependencies_flagged") or [],
        "predicted_lead_time": None,
        "evidence_ids": quoted["evidence_ids"],
    }


def _offered_spec(quote: dict[str, Any], data_origin: str = "SYNTHETIC") -> dict[str, Any] | None:
    offered = quote.get("offered_equipment") or quote.get("offered_spec") or {}
    if not offered:
        return None
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    attributes = []
    for attr in offered.get("attributes") or offered.get("ratings") or []:
        if isinstance(attr, str):
            attributes.append(
                {
                    "attribute_key": attr,
                    "label": attr,
                    "attr": {
                        "value": None,
                        "unit": None,
                        "epistemic_status": "EXTRACTED",
                        "verification_status": "UNVERIFIED",
                        "evidence_ids": _evidence_ids(quote),
                    },
                }
            )
            continue
        key = attr.get("attribute_key") or attr.get("key") or attr.get("name")
        if not key:
            continue
        attr_body: dict[str, Any] = {
            "value": attr.get("value"),
            "unit": attr.get("unit"),
            "epistemic_status": attr.get("epistemic_status") or "EXTRACTED",
            "verification_status": "UNVERIFIED",
            "evidence_ids": attr.get("evidence_ids") or _evidence_ids(quote),
            "premises": [],
        }
        if attr.get("method"):
            attr_body["method"] = attr["method"]
        attributes.append(
            {
                "attribute_key": key,
                "label": attr.get("label") or key,
                "attr": attr_body,
            }
        )
    source_docs = quote.get("source_document_ids") or (
        [quote["source_document_id"]] if quote.get("source_document_id") else []
    )
    return {
        "specification_id": offered.get("specification_id") or f"SPEC-{quote.get('quotation_id', 'Q')}",
        "subject_type": "QUOTED_ITEM",
        "subject_id": quote.get("quotation_id"),
        "specificity": offered.get("specificity") or "MODEL_LEVEL",
        "attributes": attributes,
        "configuration_notes": offered.get("configuration_notes") or [],
        "source_document_ids": source_docs,
        "record_version": offered.get("record_version") or quote.get("record_version") or 1,
        "data_origin": offered.get("data_origin") or quote.get("data_origin") or data_origin,
        "created_at": offered.get("created_at") or quote.get("created_at") or now_iso,
        "updated_at": offered.get("updated_at") or quote.get("updated_at") or now_iso,
    }


def _predicted_lead_time(quote: dict[str, Any]) -> dict[str, Any] | None:
    history = quote.get("documented_delivery_history") or quote.get("delivery_history")
    if not history:
        return None
    values = []
    evidence = []
    for entry in history:
        if isinstance(entry, dict):
            value = entry.get("weeks") or entry.get("value")
            if isinstance(value, (int, float)):
                values.append(float(value))
            evidence.extend(entry.get("evidence_ids") or [])
        elif isinstance(entry, (int, float)):
            values.append(float(entry))
    if not values:
        return None
    return {
        "value": round(sum(values) / len(values), 2),
        "unit": "WEEKS",
        "basis_evidence_ids": _dedupe(evidence + _evidence_ids(quote)),
        "null_reason": None,
    }


def _commercial_risks(quote: dict[str, Any], decision_by: date | None, as_of: date) -> list[str]:
    risks: list[str] = []
    qid = quote.get("quotation_id", "quotation")
    validity = parse_date(quote.get("validity_until"))
    if validity and decision_by and validity < decision_by:
        risks.append(f"{qid}: quotation validity expires {validity.isoformat()} before the decision-by date.")
    elif validity and validity < as_of:
        risks.append(f"{qid}: quotation validity has already expired.")
    if not quote.get("currency"):
        risks.append(f"{qid}: quotation currency is missing.")
    unpriced = [line.get("description") for line in quote.get("line_items") or [] if line.get("unit_price") is None]
    if unpriced:
        risks.append(f"{qid}: unpriced line item(s): {', '.join(str(u) for u in unpriced)}.")
    terms = quote.get("commercial_terms") or {}
    if str(terms.get("price_adjustment", "")).strip():
        risks.append(f"{qid}: price-adjustment clause present; review exposure.")
    if terms.get("warranty") in {None, "", "UNCLEAR"}:
        risks.append(f"{qid}: warranty terms are unclear or missing.")
    payment = terms.get("payment_terms")
    if payment and any(word in str(payment).lower() for word in ("advance", "prepaid", "upfront")):
        risks.append(f"{qid}: payment terms require advance payment.")
    delivery = quote.get("delivery") or quote.get("quoted_delivery")
    if delivery and not (delivery.get("remedies") or delivery.get("liquidated_damages")):
        risks.append(f"{qid}: delivery commitment has no stated remedy or liquidated damages.")
    return risks


def _quote_scope_gaps(quote: dict[str, Any]) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    qid = quote.get("quotation_id")
    terms = quote.get("commercial_terms") or {}
    for key in _COMMERCIAL_CATEGORIES:
        term = terms.get(key.lower()) or terms.get(key)
        if isinstance(term, dict) and term.get("included") is False:
            gaps.append(
                {
                    "quotation_id": qid,
                    "scope_item": key,
                    "status": "EXCLUDED",
                    "adjustment_input_needed": f"Supply the {key.replace('_', ' ').lower()} cost or decide to exclude it.",
                }
            )
    for line in quote.get("line_items") or []:
        if line.get("partial") or line.get("scope_status") == "PARTIAL":
            gaps.append(
                {
                    "quotation_id": qid,
                    "scope_item": line.get("description") or "line item",
                    "status": "PARTIAL",
                    "adjustment_input_needed": "Supply the missing quantity or scope value.",
                }
            )
        if line.get("scope_status") == "UNCLEAR" or line.get("ambiguous"):
            gaps.append(
                {
                    "quotation_id": qid,
                    "scope_item": line.get("description") or "line item",
                    "status": "UNCLEAR",
                    "adjustment_input_needed": "Clarify the quoted scope.",
                }
            )
    return gaps


def _level_matrix(quotations: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    scope: list[str] = []
    for quote in quotations:
        for line in quote.get("line_items") or []:
            name = str(line.get("description") or line.get("name") or "").strip()
            if name and name not in scope:
                scope.append(name)
    matrix: dict[str, Any] = {"common_scope_items": scope, "quotations": {}}
    gaps: list[dict[str, Any]] = []
    for quote in quotations:
        qid = quote.get("quotation_id")
        included = {str(line.get("description") or line.get("name") or "").strip(): line for line in quote.get("line_items") or []}
        row: dict[str, Any] = {}
        for item in scope:
            line = included.get(item)
            if line is None:
                row[item] = {"status": "EXCLUDED", "evidence_ids": _evidence_ids(quote)}
                gaps.append(
                    {
                        "quotation_id": qid,
                        "scope_item": item,
                        "status": "EXCLUDED",
                        "adjustment_input_needed": "Add the missing scope item or confirm it is intentionally excluded.",
                    }
                )
            elif line.get("partial"):
                row[item] = {"status": "PARTIAL", "evidence_ids": line.get("evidence_ids") or _evidence_ids(quote)}
            elif line.get("scope_status") == "UNCLEAR":
                row[item] = {"status": "UNCLEAR", "evidence_ids": line.get("evidence_ids") or _evidence_ids(quote)}
            else:
                row[item] = {"status": "INCLUDED", "evidence_ids": line.get("evidence_ids") or _evidence_ids(quote)}
        matrix["quotations"][qid] = row
    return matrix, gaps


def _supplier_summary(supplier_id: str, record: dict[str, Any]) -> dict[str, Any]:
    evidence = {
        "certifications": bool(record.get("certifications")),
        "references": bool(record.get("references")),
        "prior_records": bool(record.get("prior_records") or record.get("performance_records")),
        "financial_statements": bool(record.get("financial_statements")),
        "capacity_statements": bool(record.get("capacity_statements")),
    }
    return {
        "supplier_id": supplier_id,
        "name": record.get("name"),
        "evidence": evidence,
        "evidence_ids": _evidence_ids(record),
        "note": "Only stored supplier evidence is reported; no reputation or market position is inferred.",
    }


def _commercial_gate(
    quotations: list[dict[str, Any]],
    normalised_quotes: list[dict[str, Any]],
    checked: list[dict[str, Any]],
    not_checked: list[dict[str, Any]],
    confidence_items: list[dict[str, Any]],
) -> dict[str, Any]:
    # Build the standard checks once, so the gate is populated even on early return.
    checks = list(checked)
    missing = list(not_checked)
    items = list(confidence_items)
    if not quotations:
        missing.append(not_checked_item("CHK-C-QUOTES", "At least one priced quotation exists", "MISSING_DOCUMENT", "QUOTATION"))
        items.append(confidence_item("CHK-C-QUOTES", True, checked=False))
    for name, label, present in [
        ("CURRENCY", "Quotation currency stated", any(q.get("currency") for q in quotations)),
        ("FREIGHT", "Freight/incoterm stated", any((q.get("commercial_terms") or {}).get("freight") for q in quotations)),
        ("TAXES", "Taxes/duties stated", any((q.get("commercial_terms") or {}).get("taxes") for q in quotations)),
        ("DELIVERY", "Quoted delivery stated", any(q.get("delivery") or q.get("quoted_delivery") for q in quotations)),
        ("VALIDITY", "Quotation validity stated", any(q.get("validity_until") for q in quotations)),
        ("WARRANTY", "Warranty terms stated", any((q.get("commercial_terms") or {}).get("warranty") for q in quotations)),
    ]:
        cid = f"CHK-C-{name}"
        if present:
            checks.append(check_item(cid, label))
        else:
            missing.append(not_checked_item(cid, label, "MISSING_DOCUMENT", name))
            items.append(confidence_item(cid, True, checked=False))
    evidence_ids = sorted({eid for q in quotations for eid in _evidence_ids(q)})
    return {
        "gate_id": "C_COMMERCIAL",
        "checked": checks,
        "not_checked": missing,
        "findings": [],
        "evidence_ids": evidence_ids,
    }


def _confidence_inputs(
    normalised_quotes: list[dict[str, Any]],
    checked: list[dict[str, Any]],
    not_checked: list[dict[str, Any]],
    confidence_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    items = list(confidence_items)
    for item in checked:
        if not any(ci["item_id"] == item["check_id"] for ci in items):
            items.append(confidence_item(item["check_id"], True, checked=True))
    for item in not_checked:
        if not any(ci["item_id"] == item["check_id"] for ci in items):
            items.append(confidence_item(item["check_id"], True, checked=False))
    if not items:
        return []
    return [
        {
            "gate_id": "C_COMMERCIAL",
            "determination_mode": "STATUS_PASS" if normalised_quotes and all(q.get("comparable") for q in normalised_quotes) and not not_checked else "STATUS_UNRESOLVED",
            "items": items,
            "independent_agreeing_records": len([q for q in normalised_quotes if q.get("comparable")]),
            "disagreeing_records": len([q for q in normalised_quotes if q.get("comparable") is False]),
            "technical_uncertainty_flags": [],
            "unresolved_conflict": False,
            "has_t1_verification": False,
            "has_unit_level_evidence": False,
            "agent_failed": False,
        }
    ]


def _procurement_handoffs(scope_gaps: list[dict[str, Any]], risks: list[str], quotations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    handoffs: list[dict[str, Any]] = []
    if scope_gaps:
        handoffs.append(
            {
                "reason_code": "QUOTATION_GAP",
                "suggested_role": "PROCUREMENT_LEAD",
                "suggested_agent": None,
                "question": "Resolve quotation scope gaps before comparing totals: "
                + ", ".join(sorted({g["scope_item"] for g in scope_gaps}))[:400],
                "evidence_ids": [],
            }
        )
    if len(quotations) <= 1:
        handoffs.append(
            {
                "reason_code": "HIGH_IMPACT_DECISION",
                "suggested_role": "PROCUREMENT_LEAD",
                "suggested_agent": None,
                "question": "Single-source quotation; obtain additional competitive bids before a procurement commitment.",
                "evidence_ids": [],
            }
        )
    if any("expires" in r or "expired" in r for r in risks):
        handoffs.append(
            {
                "reason_code": "QUOTATION_GAP",
                "suggested_role": "PROCUREMENT_LEAD",
                "suggested_agent": None,
                "question": "A quotation may expire before the decision-by date; confirm validity or re-quote.",
                "evidence_ids": [],
            }
        )
    return handoffs


def _missing_information(missing_details: list[str], scope_gaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    info = [
        {"item": detail, "needed_for": "C_COMMERCIAL", "suggested_source": "PROCUREMENT_LEAD"}
        for detail in missing_details
    ]
    for gap in scope_gaps:
        info.append(
            {
                "item": f"{gap['scope_item']} adjustment for {gap['quotation_id']}",
                "needed_for": "C_COMMERCIAL",
                "suggested_source": "PROCUREMENT_LEAD",
            }
        )
    return info


def _evidence_ids(record: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    if isinstance(record.get("evidence_ids"), list):
        ids.extend(str(e) for e in record["evidence_ids"] if e)
    for value in record.values():
        if isinstance(value, dict) and isinstance(value.get("evidence_ids"), list):
            ids.extend(str(e) for e in value["evidence_ids"] if e)
    return _dedupe(ids)


def _dedupe(values: list[Any]) -> list[Any]:
    out: list[Any] = []
    for value in values:
        if value is not None and value not in out:
            out.append(value)
    return out


def _tool_error(tool: str, exc: Exception) -> dict[str, Any]:
    return {
        "error_code": "TOOL_FAILURE",
        "message": str(exc),
        "retryable": True,
        "tool": tool,
        "field_errors": [],
        "what_could_not_be_determined": [tool],
    }
