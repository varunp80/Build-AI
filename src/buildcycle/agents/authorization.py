"""Agent 4: Ownership & Transfer Authorization.

Identifies title/control, transfer conditions and approval requirements, and
reports the state of stored authorization records.  It never approves a transfer,
never predicts approval and never states legal conclusions.

Store access is limited to the Agent 4 allow-list: ``get_record``,
``search_passages``, ``read_document_region`` and ``validate_evidence``.  Because
``search_records`` is deliberately not on that list, the agent follows references
on the Equipment record (``ownership_record_ids`` / ``authorization_record_ids``)
or accepts explicit record ids in the request constraints for deterministic
tests.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from buildcycle.agents.common import agent_result, check_item, confidence_item, finding, not_checked_item
from buildcycle.contracts.models import AgentRequest

_OWNERSHIP_CLASSES = {
    "OWNER_FURNISHED",
    "CONTRACTOR_OWNED",
    "LEASED",
    "RENTED",
    "CONSIGNED",
    "SUPPLIER_TITLE_RETAINED",
    "OTHER_RESTRICTED",
    "UNKNOWN",
}
_AUTH_STATES = {
    "AUTHORIZATION_RECORDED",
    "APPROVAL_REQUIRED_NOT_OBTAINED",
    "PROHIBITED_BY_RECORD",
    "UNDETERMINED",
}


async def run_assess_transfer_authorization(request: dict[str, Any], tool_ctx) -> dict[str, Any]:
    req = AgentRequest.model_validate(deepcopy(request))
    constraints = req.constraints.model_dump() if req.constraints else {}
    receiving_projects = list(req.project_ids)
    errors: list[dict[str, Any]] = []

    entries: list[dict[str, Any]] = []
    checked: list[dict[str, Any]] = []
    not_checked: list[dict[str, Any]] = []
    confidence_items: list[dict[str, Any]] = []
    handoffs: list[dict[str, Any]] = []
    missing_information: list[dict[str, Any]] = []
    evidence_all: list[str] = []
    ownership_conflict = False
    recorded_count = 0

    for equipment_id in req.equipment_ids:
        equipment = await _get(tool_ctx, "Equipment", equipment_id, errors)
        ownership_records = await _related(
            tool_ctx,
            "OwnershipRecord",
            _ids(equipment, "ownership_record_ids", "ownership_record_id")
            + list(constraints.get("ownership_record_ids") or []),
            errors,
        )
        authorization_records = await _related(
            tool_ctx,
            "TransferAuthorization",
            _ids(equipment, "authorization_record_ids", "authorization_record_id")
            + list(constraints.get("authorization_record_ids") or []),
            errors,
        )
        # Explicit inline fixtures (deterministic tests) are accepted as records.
        ownership_records += list(constraints.get("ownership_records") or [])
        authorization_records += list(constraints.get("authorization_records") or [])

        ownership = _pick_ownership(ownership_records, equipment_id)
        ownership_class = _ownership_class(ownership)
        if ownership.get("verified_ownership_conflict") or _has_conflicting_owners(ownership_records):
            ownership_conflict = True
            ownership_class = "UNKNOWN"

        required_approvers = _required_approvers(ownership, authorization_records)
        applicable_auth = [
            a for a in authorization_records if _authorization_covers(a, equipment_id, receiving_projects)
        ]

        # Resolve stored EV-* evidence IDs from approval/basis documents when referenced by document_id
        doc_evidence_map = await _resolve_auth_doc_evidence(
            tool_ctx, equipment_id, receiving_projects, applicable_auth, errors
        )
        # Filter out approvals backed solely by T3/T4 (e.g. DRAFT_DOCUMENT / EMAIL)
        valid_auth = []
        for a in applicable_auth:
            filtered_approvals = [
                app for app in (a.get("approvals") or [])
                if _approval_has_valid_tier(app, doc_evidence_map)
            ]
            if filtered_approvals or a.get("authorization_state") == "PROHIBITED_BY_RECORD":
                copy_a = dict(a)
                copy_a["approvals"] = filtered_approvals
                valid_auth.append(copy_a)
        applicable_auth = valid_auth

        authorization_state = _authorization_state(applicable_auth, required_approvers, ownership)
        if authorization_state == "AUTHORIZATION_RECORDED":
            recorded_count += 1

        flags = _flags(ownership, authorization_records)
        missing_documents = _missing_documents(ownership, applicable_auth, required_approvers)
        next_step = _next_step(authorization_state, required_approvers, receiving_projects)
        transfer_conditions = _transfer_conditions(ownership, authorization_records)

        ownership_eids = _evidence_ids(ownership)
        cond_eids = _dedupe(
            [eid for c in transfer_conditions for eid in (c.get("evidence_ids") or [])]
            + ownership_eids
        )
        auth_eids = _dedupe(
            [eid for a in applicable_auth for eid in _evidence_ids(a)]
            + [eid for eids in doc_evidence_map.values() for eid in eids]
        )
        evidence_all.extend(ownership_eids + cond_eids + auth_eids)

        origin_val = req.data_origin.value if hasattr(req.data_origin, "value") else req.data_origin
        entries.append(
            {
                "equipment_id": equipment_id,
                "ownership": _normalise_ownership(ownership, equipment_id, origin_val),
                "authorization": _normalise_authorization(
                    applicable_auth[0] if applicable_auth else {},
                    equipment_id,
                    receiving_projects[0] if receiving_projects else "UNKNOWN",
                    authorization_state,
                    required_approvers,
                    missing_documents,
                    next_step,
                    transfer_conditions,
                    origin_val,
                ),
            }
        )

        # G4 checks
        has_ownership = bool(ownership)
        auth_ok = authorization_state == "AUTHORIZATION_RECORDED"
        cond_ok = bool(transfer_conditions) or not required_approvers
        approvers_ok = bool(applicable_auth) and all(
            _approver_satisfied(a, applicable_auth) for a in required_approvers
        )
        for cid, ok, desc, reason, miss, check_eids in [
            (
                f"CHK-{equipment_id}-OWNERSHIP",
                has_ownership,
                "Ownership/title record present",
                "MISSING_DOCUMENT",
                "OWNERSHIP_RECORD",
                ownership_eids,
            ),
            (
                f"CHK-{equipment_id}-CONDITIONS",
                cond_ok,
                "Transfer conditions identified",
                "MISSING_DOCUMENT",
                "CONTRACT_TRANSFER_CLAUSE",
                cond_eids,
            ),
            (
                f"CHK-{equipment_id}-AUTHORIZATION",
                auth_ok,
                "Signed authorization covers this equipment, project and scope",
                "MISSING_DOCUMENT",
                "AUTHORIZATION_OR_CONSENT",
                auth_eids,
            ),
            (
                f"CHK-{equipment_id}-APPROVERS",
                approvers_ok,
                "Every required approver has a stored approval",
                "MISSING_DOCUMENT",
                "APPROVALS",
                auth_eids,
            ),
        ]:
            if ok:
                checked.append(check_item(cid, desc))
            else:
                not_checked.append(not_checked_item(cid, desc, reason, miss))
            confidence_items.append(
                confidence_item(
                    cid,
                    True,
                    checked=ok,
                    evidence_id=(check_eids[0] if ok and check_eids else None),
                    tier="T2" if ok else "T3",
                    source_reliability="HIGH" if ok else "MEDIUM",
                )
            )

        if not has_ownership:
            missing_information.append(
                {"item": f"Ownership record for {equipment_id}", "needed_for": "G4_AUTHORIZATION", "suggested_source": "CONTRACTS_LEGAL"}
            )
            handoffs.append(
                {
                    "reason_code": "CONFLICTING_OWNERSHIP",
                    "suggested_role": "DATA_STEWARD",
                    "suggested_agent": None,
                    "question": f"Provide the ownership/title record for {equipment_id}; missing ownership is not transfer permission.",
                    "evidence_ids": ownership_eids,
                }
            )
        if ownership_conflict:
            handoffs.append(
                {
                    "reason_code": "CONFLICTING_OWNERSHIP",
                    "suggested_role": "CONTRACTS_LEGAL",
                    "suggested_agent": None,
                    "question": f"Resolve conflicting ownership evidence for {equipment_id}.",
                    "evidence_ids": ownership_eids,
                }
            )
        if authorization_state == "APPROVAL_REQUIRED_NOT_OBTAINED":
            handoffs.append(
                {
                    "reason_code": "MISSING_TRANSFER_AUTHORIZATION",
                    "suggested_role": "OWNER_REPRESENTATIVE",
                    "suggested_agent": None,
                    "question": (
                        f"Obtain signed transfer authorization covering {equipment_id} to "
                        f"{receiving_projects[0] if receiving_projects else 'the receiving project'}."
                    ),
                    "evidence_ids": sorted(set(ownership_eids + auth_eids)),
                }
            )
            missing_information.append(
                {
                    "item": "Signed transfer authorization / approver records",
                    "needed_for": "G4_AUTHORIZATION",
                    "suggested_source": "OWNER_REPRESENTATIVE",
                }
            )
        if authorization_state == "PROHIBITED_BY_RECORD":
            handoffs.append(
                {
                    "reason_code": "LEGAL_OR_CONTRACT_INTERPRETATION",
                    "suggested_role": "CONTRACTS_LEGAL",
                    "suggested_agent": None,
                    "question": f"A record prohibits transfer of {equipment_id}; legal/contract review is required.",
                    "evidence_ids": sorted(set(ownership_eids + auth_eids)),
                }
            )
        if flags:
            handoffs.append(
                {
                    "reason_code": "LEGAL_OR_CONTRACT_INTERPRETATION",
                    "suggested_role": "CONTRACTS_LEGAL",
                    "suggested_agent": None,
                    "question": f"Review warranty/insurance/responsibility implications for {equipment_id}.",
                    "evidence_ids": sorted(set(ownership_eids + auth_eids)),
                }
            )

    findings: list[dict[str, Any]] = []
    for entry in entries:
        eq_id = entry["equipment_id"]
        own_eids = _evidence_ids(entry["ownership"])
        if own_eids:
            built = finding(
                f"FND-{eq_id}-ownership",
                eq_id,
                "ownership_class",
                value=entry["ownership"]["ownership_class"],
                evidence_ids=own_eids,
                evidence_tier="T2",
                method="ownership_record",
            )
            if built:
                findings.append(built)
        if evidence_all:
            built_auth = finding(
                f"FND-{eq_id}-authorization",
                eq_id,
                "authorization_state",
                value=entry["authorization"]["authorization_state"],
                evidence_ids=sorted(set(evidence_all)),
                evidence_tier="T2",
                method="authorization_record",
            )
            if built_auth:
                findings.append(built_auth)

    gate = {
        "gate_id": "G4_AUTHORIZATION",
        "checked": checked,
        "not_checked": not_checked,
        "findings": findings,
        "evidence_ids": sorted(set(evidence_all)),
    }
    confidence_inputs = []
    if confidence_items:
        confidence_inputs.append(
            {
                "gate_id": "G4_AUTHORIZATION",
                "determination_mode": "STATUS_PASS" if entries and not not_checked else "STATUS_UNRESOLVED",
                "items": confidence_items,
                "independent_agreeing_records": recorded_count,
                "disagreeing_records": 1 if ownership_conflict else 0,
                "technical_uncertainty_flags": ([{"flag": "CONFLICTING_OWNERSHIP", "severity": "HIGH"}] if ownership_conflict else []),
                "unresolved_conflict": ownership_conflict,
                "has_t1_verification": False,
                "has_unit_level_evidence": False,
                "agent_failed": False,
            }
        )

    status = "COMPLETE" if entries and not not_checked else "PARTIAL"
    return agent_result(
        req,
        status=status,
        gate_findings=[gate],
        payload={"authorizations": entries},
        handoff_suggestions=handoffs,
        missing_information=missing_information,
        confidence_inputs=confidence_inputs,
        errors=errors,
        run_notes=(
            f"Assessed ownership/authorization for {len(entries)} equipment record(s). "
            "Identifies records and missing approvals only; never approves a transfer or gives legal advice."
        ),
    )


async def _get(tool_ctx, entity_type: str, entity_id: str, errors: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        resp = await tool_ctx.call("get_record", {"entity_type": entity_type, "entity_id": entity_id})
        return resp.get("record") or {}
    except Exception as exc:  # noqa: BLE001 - absent entity becomes a reported gap
        if "unknown" not in str(exc).lower():
            errors.append(_tool_error(f"get_record({entity_type})", exc))
        return {}


async def _related(tool_ctx, entity_type: str, ids: list[str], errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for entity_id in _dedupe(ids):
        record = await _get(tool_ctx, entity_type, entity_id, errors)
        if record:
            out.append(record)
    return out


def _ids(record: dict[str, Any], plural: str, singular: str) -> list[str]:
    values = record.get(plural)
    if isinstance(values, list):
        return [str(v) for v in values if v]
    single = record.get(singular)
    return [str(single)] if single else []


def _dedupe(values: list[Any]) -> list[str]:
    seen: list[str] = []
    for value in values:
        text = str(value)
        if text and text not in seen:
            seen.append(text)
    return seen


def _pick_ownership(records: list[dict[str, Any]], equipment_id: str) -> dict[str, Any]:
    for record in records:
        if record.get("equipment_id") in {None, equipment_id}:
            return record
    return records[0] if records else {}


def _ownership_class(record: dict[str, Any]) -> str:
    cls = record.get("ownership_class")
    return cls if cls in _OWNERSHIP_CLASSES else "UNKNOWN"


def _has_conflicting_owners(records: list[dict[str, Any]]) -> bool:
    classes = {r.get("ownership_class") for r in records if r.get("ownership_class")}
    title_holders = {
        str((r.get("title_holder") or {}).get("value"))
        for r in records
        if isinstance(r.get("title_holder"), dict) and (r.get("title_holder") or {}).get("value")
    }
    return len(classes) > 1 or len(title_holders) > 1


def _required_approvers(ownership: dict[str, Any], auth_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    approvers = list(ownership.get("required_approvers") or [])
    for auth in auth_records:
        for approver in auth.get("required_approvers") or []:
            if approver not in approvers:
                approvers.append(approver)
    return approvers


def _normalise_approver(approver: Any) -> dict[str, Any]:
    if isinstance(approver, str):
        return {"role": approver, "required": True}
    if isinstance(approver, dict):
        return approver
    return {"role": "UNKNOWN", "required": True}


def _approver_satisfied(approver: Any, auth_records: list[dict[str, Any]]) -> bool:
    approver = _normalise_approver(approver)
    role = approver.get("role")
    party = approver.get("party")
    for auth in auth_records:
        for approval in auth.get("approvals") or []:
            if not isinstance(approval, dict) or not _is_granted(approval):
                continue
            app_role = approval.get("role")
            app_party = approval.get("party")
            if role and app_role and app_role == role:
                return True
            if party and app_party and str(app_party).strip().lower() == str(party).strip().lower():
                return True
    return False


async def _resolve_auth_doc_evidence(
    tool_ctx,
    equipment_id: str,
    receiving_projects: list[str],
    auth_records: list[dict[str, Any]],
    errors: list[dict[str, Any]],
) -> dict[str, list[str]]:
    """Resolve stored EV-* evidence IDs for document_id references on TransferAuthorization."""
    doc_ids: list[str] = []
    for auth in auth_records:
        for app in auth.get("approvals") or []:
            if isinstance(app, dict) and app.get("document_id"):
                doc_ids.append(str(app["document_id"]))
        for req_app in auth.get("required_approvers") or []:
            if isinstance(req_app, dict) and req_app.get("basis_document_id"):
                doc_ids.append(str(req_app["basis_document_id"]))
    doc_ids = _dedupe(doc_ids)
    out: dict[str, list[str]] = {}
    if not doc_ids:
        return out
    terms = [equipment_id] + receiving_projects + ["consent", "approval", "authorization", "transfer", "owner", "clause"]
    query = " ".join(t for t in terms if t)
    for doc_id in doc_ids:
        try:
            resp = await tool_ctx.call("search_passages", {"document_ids": [doc_id], "query": query, "limit": 5})
            passages = resp.get("passages", [])
            eids = [p.get("evidence_id") for p in passages if isinstance(p, dict) and p.get("evidence_id")]
            if eids:
                val = await tool_ctx.call("validate_evidence", {"claims": [{"evidence_id": eid} for eid in eids]})
                valid_eids = [
                    r["evidence_id"]
                    for r in val.get("results", [])
                    if r.get("resolves") and r.get("hash_ok", True) and r.get("tier") in {"T1", "T2"}
                ]
                out[doc_id] = valid_eids
        except Exception as exc:  # noqa: BLE001
            errors.append(_tool_error(f"search_passages({doc_id})", exc))
    return out


def _approval_has_valid_tier(approval: dict[str, Any], doc_evidence_map: dict[str, list[str]]) -> bool:
    doc_id = approval.get("document_id")
    if not doc_id:
        return True
    # If document_id is specified, it must resolve to valid T1/T2 evidence (never T3/T4 draft)
    return bool(doc_evidence_map.get(str(doc_id)))


def _is_granted(approval: dict[str, Any]) -> bool:
    state = str(approval.get("status") or approval.get("decision") or "").upper()
    return state in {"GRANTED", "APPROVED", "SIGNED"}


def _authorization_covers(record: dict[str, Any], equipment_id: str, receiving_projects: list[str]) -> bool:
    if record.get("equipment_id") not in {None, equipment_id}:
        return False
    to_project = record.get("to_project_id")
    if to_project and receiving_projects and to_project not in receiving_projects:
        return False
    return record.get("authorization_state") == "AUTHORIZATION_RECORDED" or bool(record.get("approvals"))


def _authorization_state(auth_records: list[dict[str, Any]], approvers: list[dict[str, Any]], ownership: dict[str, Any]) -> str:
    if ownership.get("prohibited_by_record"):
        return "PROHIBITED_BY_RECORD"
    if not ownership:
        return "UNDETERMINED"
    for record in auth_records:
        state = record.get("authorization_state")
        if state in _AUTH_STATES:
            if state == "AUTHORIZATION_RECORDED":
                if not approvers or all(_approver_satisfied(a, [record]) for a in approvers):
                    return "AUTHORIZATION_RECORDED"
            elif state == "PROHIBITED_BY_RECORD":
                return "PROHIBITED_BY_RECORD"
    if approvers:
        if all(_approver_satisfied(a, auth_records) for a in approvers):
            return "AUTHORIZATION_RECORDED"
        return "APPROVAL_REQUIRED_NOT_OBTAINED"
    return "UNDETERMINED"


def _flags(ownership: dict[str, Any], auth_records: list[dict[str, Any]]) -> list[str]:
    flags: list[str] = []
    for record in [ownership, *auth_records]:
        for flag in record.get("flags") or []:
            if flag in {"WARRANTY", "INSURANCE", "RESPONSIBILITY", "LIEN_OR_ENCUMBRANCE"} and flag not in flags:
                flags.append(flag)
    return flags


def _missing_documents(ownership: dict[str, Any], auth_records: list[dict[str, Any]], approvers: list[dict[str, Any]]) -> list[str]:
    missing: list[str] = []
    if not ownership:
        missing.append("OWNERSHIP_RECORD")
    for record in [ownership, *auth_records]:
        for doc in record.get("missing_documents") or []:
            if doc not in missing:
                missing.append(doc)
    if approvers and not all(_approver_satisfied(a, auth_records) for a in approvers):
        if "SIGNED_APPROVALS" not in missing:
            missing.append("SIGNED_APPROVALS")
    return missing


def _next_step(state: str, approvers: list[dict[str, Any]], receiving_projects: list[str]) -> dict[str, Any] | None:
    if state == "AUTHORIZATION_RECORDED":
        return None
    roles = [str(_normalise_approver(a).get("role")) for a in approvers] or ["OWNER_REPRESENTATIVE"]
    return {
        "required_role": roles[0],
        "document_needed": "Signed transfer authorization or consent",
        "to_project_id": receiving_projects[0] if receiving_projects else None,
        "note": "Proposal only; a human must obtain and sign the record.",
    }


def _transfer_conditions(ownership: dict[str, Any], auth_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    conditions: list[dict[str, Any]] = []
    for record in [ownership, *auth_records]:
        for condition in record.get("transfer_conditions") or []:
            if isinstance(condition, dict):
                conditions.append(condition)
            elif isinstance(condition, str):
                conditions.append({"condition_text": condition, "evidence_ids": _evidence_ids(record)})
    return conditions


def _evidence_ids(record: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    if isinstance(record.get("evidence_ids"), list):
        ids.extend(str(e) for e in record["evidence_ids"] if e)
    for field in ("title_holder", "custodian"):
        value = record.get(field)
        if isinstance(value, dict) and isinstance(value.get("evidence_ids"), list):
            ids.extend(str(e) for e in value["evidence_ids"] if e)
    for list_field in ("transfer_conditions", "third_party_interests", "approvals"):
        for item in record.get(list_field) or []:
            if isinstance(item, dict) and isinstance(item.get("evidence_ids"), list):
                ids.extend(str(e) for e in item["evidence_ids"] if e)
    return _dedupe(ids)


def _normalise_ownership(record: dict[str, Any], equipment_id: str, data_origin: str = "SYNTHETIC") -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = {
        "ownership_record_id": record.get("ownership_record_id") or f"OWN-MISSING-{equipment_id}",
        "equipment_id": equipment_id,
        "ownership_class": _ownership_class(record),
        "title_holder": record.get("title_holder"),
        "custodian": record.get("custodian"),
        "third_party_interests": record.get("third_party_interests") or [],
        "transfer_conditions": _transfer_conditions(record, []),
        "flags": _flags(record, []),
        "verification_status": record.get("verification_status") or "UNVERIFIED",
        "record_version": record.get("record_version") or 1,
        "data_origin": record.get("data_origin") or data_origin,
        "created_at": record.get("created_at") or now_iso,
        "updated_at": record.get("updated_at") or now_iso,
    }
    return base


def _normalise_authorization(
    record: dict[str, Any],
    equipment_id: str,
    to_project_id: str,
    state: str,
    approvers: list[dict[str, Any]],
    missing_documents: list[str],
    next_step: dict[str, Any] | None,
    transfer_conditions: list[dict[str, Any]],
    data_origin: str = "SYNTHETIC",
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "authorization_id": record.get("authorization_id") or f"AUTH-MISSING-{equipment_id}",
        "equipment_id": equipment_id,
        "from_project_id": record.get("from_project_id"),
        "to_project_id": to_project_id,
        "scope": record.get("scope"),
        "required_approvers": [_normalise_approver(a) for a in approvers],
        "approvals": record.get("approvals") or [],
        "authorization_state": state,
        "next_approval_step": next_step,
        "missing_documents": missing_documents,
        "transfer_conditions": transfer_conditions,
        "record_version": record.get("record_version") or 1,
        "data_origin": record.get("data_origin") or data_origin,
        "created_at": record.get("created_at") or now_iso,
        "updated_at": record.get("updated_at") or now_iso,
    }


def _tool_error(tool: str, exc: Exception) -> dict[str, Any]:
    return {
        "error_code": "TOOL_FAILURE",
        "message": str(exc),
        "retryable": True,
        "tool": tool,
        "field_errors": [],
        "what_could_not_be_determined": [tool],
    }
