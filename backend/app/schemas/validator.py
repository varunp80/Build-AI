"""Canonical schema & cross-record invariant validation (`validate_schema`)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Iterable
import uuid

from jsonschema import Draft202012Validator, FormatChecker

from .loader import get_def_schema, get_schema_bundle

# Allowed NOT_APPLICABLE reason codes from Part 2 Section 4 / Part 6 scenarios
_VALID_NA_REASON_CODES = {
    "SAME_PROJECT_IN_PLACE_REUSE",
    "NEW_EQUIPMENT_NOT_YET_EXISTING_AS_ASSET",
    "NEW_EQUIPMENT_FACTORY_CONDITION",
    "NEW_PURCHASE_NO_TRANSFER",
    "NO_REFURBISHMENT_REQUIRED",
}


def _build_format_checker() -> FormatChecker:
    checker = FormatChecker()

    @checker.checks("date-time")
    def _is_datetime(value: object) -> bool:
        if not isinstance(value, str):
            return True
        try:
            normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
            datetime.fromisoformat(normalized)
            return True
        except ValueError:
            return False

    @checker.checks("date")
    def _is_date(value: object) -> bool:
        if not isinstance(value, str):
            return True
        try:
            date.fromisoformat(value)
            return True
        except ValueError:
            return False

    @checker.checks("uuid")
    def _is_uuid(value: object) -> bool:
        if not isinstance(value, str):
            return True
        try:
            uuid.UUID(value)
            return True
        except ValueError:
            return False

    return checker


_FORMAT_CHECKER = _build_format_checker()


def _format_path(path_parts: Iterable[Any]) -> str:
    parts = [str(p) for p in path_parts]
    return "/" + "/".join(parts) if parts else "/"


def _collect_evidence_ids(obj: Any, found: set[str] | None = None) -> set[str]:
    if found is None:
        found = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("evidence_id", "supersedes_evidence_id") and isinstance(v, str):
                found.add(v)
            elif k in (
                "evidence_ids",
                "basis_evidence_ids",
                "existence_evidence_ids",
                "availability_evidence_ids",
            ) and isinstance(v, list):
                for item in v:
                    if isinstance(item, str):
                        found.add(item)
            else:
                _collect_evidence_ids(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _collect_evidence_ids(item, found)
    return found


def _collect_verified_attrs(obj: Any, path: str = "/") -> list[tuple[str, dict[str, Any]]]:
    results: list[tuple[str, dict[str, Any]]] = []
    if isinstance(obj, dict):
        if "epistemic_status" in obj and "verification_status" in obj:
            if obj.get("verification_status") == "VERIFIED":
                results.append((path, obj))
        for k, v in obj.items():
            results.extend(_collect_verified_attrs(v, f"{path.rstrip('/')}/{k}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            results.extend(_collect_verified_attrs(item, f"{path.rstrip('/')}/{idx}"))
    return results


def _collect_confidence_items(obj: Any, path: str = "/") -> list[tuple[str, dict[str, Any]]]:
    results: list[tuple[str, dict[str, Any]]] = []
    if isinstance(obj, dict):
        if "item_id" in obj and "mandatory" in obj and "checked" in obj:
            results.append((path, obj))
        for k, v in obj.items():
            results.extend(_collect_confidence_items(v, f"{path.rstrip('/')}/{k}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            results.extend(_collect_confidence_items(item, f"{path.rstrip('/')}/{idx}"))
    return results


def _check_option_assessment(opt: dict[str, Any], violations: list[dict[str, str]], store: Any = None) -> None:
    opt_id = opt.get("option_id", "<unknown>")
    tier = opt.get("tier")
    elim = opt.get("elimination_reasons")
    dims = opt.get("dimensions") or {}

    failing: list[str] = []
    unresolved: list[str] = []
    for gid, dim in dims.items():
        if not isinstance(dim, dict):
            continue
        status = dim.get("status")
        if status == "FAIL":
            failing.append(gid)
        elif status == "UNRESOLVED":
            unresolved.append(gid)

        if status == "NOT_APPLICABLE":
            rc = dim.get("reason_code")
            if not rc:
                violations.append({
                    "rule_id": "P9_NOT_APPLICABLE_REASON_CODE",
                    "detail": f"Option {opt_id} dimension {gid} is NOT_APPLICABLE without reason_code",
                })
            if dim.get("confidence") is not None:
                violations.append({
                    "rule_id": "P9_NOT_APPLICABLE_CONFIDENCE_NULL",
                    "detail": f"Option {opt_id} dimension {gid} is NOT_APPLICABLE so confidence must be null",
                })

        if status == "PASS":
            conf = dim.get("confidence") or {}
            caps = conf.get("caps_applied") or []
            if "NO_T1_T2_EVIDENCE" in caps:
                violations.append({
                    "rule_id": "P9_NO_PASS_ON_T3_T4",
                    "detail": f"Option {opt_id} dimension {gid} is PASS despite NO_T1_T2_EVIDENCE cap",
                })

            # Fix 3: When store is available, directly resolve every evidence_id and verify
            # actual registered tiers from the database (never trust model-supplied tiers/caps).
            if store is not None and hasattr(store, "get_evidence"):
                dim_ev_ids = dim.get("evidence_ids") or []
                if not dim_ev_ids:
                    violations.append({
                        "rule_id": "P9_NO_PASS_ON_T3_T4",
                        "detail": f"Option {opt_id} dimension {gid} is PASS with no supporting evidence_ids",
                    })
                else:
                    resolved_tiers: list[str] = []
                    for ev_id in dim_ev_ids:
                        ev_rec = store.get_evidence(ev_id)
                        if ev_rec is None:
                            violations.append({
                                "rule_id": "P9_EVIDENCE_IDS_RESOLVE",
                                "detail": f"Option {opt_id} dimension {gid} cites unresolved evidence_id '{ev_id}'",
                            })
                        else:
                            # Cross-check document tier from documents/document_versions if available
                            tier = ev_rec.get("evidence_tier")
                            if hasattr(store, "get_document") and ev_rec.get("source_document_id"):
                                doc = store.get_document(ev_rec["source_document_id"])
                                if doc is not None and doc.get("document_version") == ev_rec.get("document_version"):
                                    tier = doc.get("tier", tier)
                            if tier:
                                resolved_tiers.append(tier)
                    if resolved_tiers and not any(t in ("T1", "T2") for t in resolved_tiers):
                        violations.append({
                            "rule_id": "P9_NO_PASS_ON_T3_T4",
                            "detail": (
                                f"Option {opt_id} dimension {gid} is PASS supported only by "
                                f"{sorted(set(resolved_tiers))} evidence; T1 or T2 evidence is required"
                            ),
                        })

    if tier == "ELIMINATED":
        if not failing:
            violations.append({
                "rule_id": "P3_OPTION_TIER_ELIMINATED",
                "detail": f"Option {opt_id} is ELIMINATED but no dimension has status FAIL",
            })
        if elim is None or set(elim) != set(failing):
            violations.append({
                "rule_id": "P2_ELIMINATION_REASONS",
                "detail": f"Option {opt_id} elimination_reasons={elim} must match failing dimensions {failing}",
            })
    elif tier == "CLEARED":
        c_status = (dims.get("C_COMMERCIAL") or {}).get("status")
        if failing or unresolved or c_status != "PASS":
            violations.append({
                "rule_id": "P3_OPTION_TIER_CLEARED",
                "detail": f"Option {opt_id} is CLEARED but has failing={failing}, unresolved={unresolved}, C_COMMERCIAL={c_status}",
            })
        if elim:
            violations.append({
                "rule_id": "P2_ELIMINATION_REASONS",
                "detail": f"Option {opt_id} is CLEARED so elimination_reasons must be empty or omitted",
            })
    elif tier == "CONDITIONAL":
        if failing or not unresolved:
            violations.append({
                "rule_id": "P3_OPTION_TIER_CONDITIONAL",
                "detail": f"Option {opt_id} is CONDITIONAL but has failing={failing}, unresolved={unresolved}",
            })
        if elim:
            violations.append({
                "rule_id": "P2_ELIMINATION_REASONS",
                "detail": f"Option {opt_id} is CONDITIONAL so elimination_reasons must be empty or omitted",
            })

    # Fix 2: Store-backed G1 invariant: G1 PASS requires stored EquipmentAvailability
    # with existence.status == VERIFIED and availability.status == RELEASE_CONFIRMED.
    # Missing availability record must fail validation, never pass or be skipped.
    g1 = dims.get("G1_AVAILABILITY") or {}
    eq_id = opt.get("equipment_id")
    if store is not None and g1.get("status") == "PASS":
        if not eq_id:
            violations.append({
                "rule_id": "P9_G1_PASS_REQUIRES_VERIFIED_RELEASE",
                "detail": f"Option {opt_id} has G1 PASS without an equipment_id",
            })
        else:
            avail_records = store.search_records_raw(
                "EquipmentAvailability", {"equipment_id": eq_id}
            ) if hasattr(store, "search_records_raw") else []
            if not avail_records:
                violations.append({
                    "rule_id": "P9_G1_PASS_REQUIRES_VERIFIED_RELEASE",
                    "detail": (
                        f"Option {opt_id} has G1 PASS for {eq_id}, but no EquipmentAvailability "
                        f"record exists in the store"
                    ),
                })
            else:
                latest = sorted(
                    avail_records,
                    key=lambda r: (int(r.get("record_version", 1)), str(r.get("as_of", ""))),
                    reverse=True,
                )[0]
                ex_status = (latest.get("existence") or {}).get("status")
                av_status = (latest.get("availability") or {}).get("status")
                if ex_status != "VERIFIED" or av_status != "RELEASE_CONFIRMED":
                    violations.append({
                        "rule_id": "P9_G1_PASS_REQUIRES_VERIFIED_RELEASE",
                        "detail": (
                            f"Option {opt_id} has G1 PASS for {eq_id}, but stored EquipmentAvailability "
                            f"has existence={ex_status}, availability={av_status}"
                        ),
                    })


def _check_final_recommendation(rec: dict[str, Any], violations: list[dict[str, str]], store: Any = None) -> None:
    opts = rec.get("option_assessments") or []
    opt_by_id = {o.get("option_id"): o for o in opts if isinstance(o, dict)}
    for o in opts:
        if isinstance(o, dict):
            _check_option_assessment(o, violations, store=store)

    decision = rec.get("decision")
    rec_opt_id = rec.get("recommended_option_id")
    if rec_opt_id is not None:
        target = opt_by_id.get(rec_opt_id)
        if not target or target.get("tier") != "CLEARED":
            violations.append({
                "rule_id": "P4_RECOMMENDED_OPTION_TIER",
                "detail": f"recommended_option_id={rec_opt_id} must reference a CLEARED option",
            })

    if decision in ("REUSE", "TRANSFER_AND_REUSE", "REFURBISH_AND_REUSE"):
        if rec_opt_id is None or rec_opt_id not in opt_by_id:
            violations.append({
                "rule_id": "P9_REUSE_REQUIRES_CLEARED_OPTION",
                "detail": f"Decision {decision} requires a valid recommended_option_id",
            })
        else:
            target = opt_by_id[rec_opt_id]
            for gid, dim in (target.get("dimensions") or {}).items():
                if dim.get("status") != "NOT_APPLICABLE":
                    if dim.get("status") != "PASS":
                        violations.append({
                            "rule_id": "P9_REUSE_REQUIRES_ALL_PASS",
                            "detail": f"Decision {decision} requires {gid} == PASS (got {dim.get('status')})",
                        })
                    band = (dim.get("confidence") or {}).get("band")
                    if band not in ("HIGH", "MEDIUM"):
                        violations.append({
                            "rule_id": "P9_REUSE_REQUIRES_CONFIDENCE_BAND",
                            "detail": f"Decision {decision} requires {gid} confidence >= MEDIUM (got {band})",
                        })

    if decision == "REQUEST_HUMAN_APPROVAL" and not rec.get("proposed_action"):
        violations.append({
            "rule_id": "P4_PROPOSED_ACTION_REQUIRED",
            "detail": "decision=REQUEST_HUMAN_APPROVAL requires non-null proposed_action",
        })

    # P9: decision_confidence.score <= min score of dependent dimensions on primary option
    dc = rec.get("decision_confidence") or {}
    dc_score = dc.get("score")
    ranked = rec.get("ranked_option_ids") or []
    primary_id = rec_opt_id or (ranked[0] if ranked else None)
    if dc_score is not None and primary_id and primary_id in opt_by_id:
        primary_dims = (opt_by_id[primary_id].get("dimensions") or {}).values()
        scores = [
            d["confidence"]["score"]
            for d in primary_dims
            if isinstance(d, dict)
            and d.get("status") != "NOT_APPLICABLE"
            and isinstance(d.get("confidence"), dict)
            and d["confidence"].get("score") is not None
        ]
        if scores and dc_score > min(scores) + 1e-9:
            violations.append({
                "rule_id": "P9_DECISION_CONFIDENCE_BOUNDED",
                "detail": f"decision_confidence.score ({dc_score}) exceeds min dependent dimension score ({min(scores)})",
            })

    if "SYNTHETIC" in (rec.get("data_origins_present") or []) and not rec.get("synthetic_data_notice"):
        violations.append({
            "rule_id": "P9_SYNTHETIC_LABELLING",
            "detail": "synthetic_data_notice is required when SYNTHETIC is present in data_origins_present",
        })

    if rec.get("no_action_authorised") is not True:
        violations.append({
            "rule_id": "P9_NO_ACTION_AUTHORISED",
            "detail": "no_action_authorised must be True",
        })


def _run_invariants(schema_ref: str, instance: Any, store: Any = None) -> list[dict[str, str]]:
    violations: list[dict[str, str]] = []
    if not isinstance(instance, dict):
        return violations

    # P6: ConfidenceItem semantics everywhere in instance
    for path, item in _collect_confidence_items(instance):
        checked = item.get("checked")
        best = item.get("best_evidence")
        if checked is True and best is None:
            violations.append({
                "rule_id": "P6_CONFIDENCE_ITEM_CHECKED",
                "detail": f"{path}: checked=true requires non-null best_evidence",
            })
        elif checked is False and best is not None:
            violations.append({
                "rule_id": "P6_CONFIDENCE_ITEM_CHECKED",
                "detail": f"{path}: checked=false requires best_evidence=null",
            })

    # P9.4: AgentResult must not contain gate status or numeric confidence in gate_findings
    if schema_ref == "AgentResult":
        for idx, gf in enumerate(instance.get("gate_findings") or []):
            if isinstance(gf, dict):
                if "status" in gf:
                    violations.append({
                        "rule_id": "P9_NO_GATE_STATUS_IN_AGENT_RESULT",
                        "detail": f"/gate_findings/{idx} contains forbidden field 'status'",
                    })
                if "confidence" in gf or "score" in gf:
                    violations.append({
                        "rule_id": "P9_NO_CONFIDENCE_SCORE_IN_AGENT_RESULT",
                        "detail": f"/gate_findings/{idx} contains forbidden numeric confidence field",
                    })

    # P9.10: Any VERIFIED Attr requires verification_event_id and >=1 evidence_id
    for path, attr in _collect_verified_attrs(instance):
        ve_id = attr.get("verification_event_id")
        ev_ids = attr.get("evidence_ids") or []
        if not ve_id or not isinstance(ve_id, str):
            violations.append({
                "rule_id": "P9_VERIFIED_ATTR_REQUIRES_EVENT",
                "detail": f"{path}: VERIFIED attribute requires verification_event_id",
            })
        if not ev_ids:
            violations.append({
                "rule_id": "P9_VERIFIED_ATTR_REQUIRES_EVIDENCE",
                "detail": f"{path}: VERIFIED attribute requires at least one evidence_id",
            })
        if store is not None and ve_id:
            ve = store.get_verification_event(ve_id) if hasattr(store, "get_verification_event") else None
            if ve is None:
                violations.append({
                    "rule_id": "P9_VERIFICATION_EVENT_EXISTS",
                    "detail": f"{path}: verification_event_id '{ve_id}' does not exist in store",
                })
            else:
                actor = ve.get("actor") or {}
                actor_kind = actor.get("kind")
                if actor_kind not in ("HUMAN", "T1_RECORD") or not str(actor.get("name") or "").strip():
                    violations.append({
                        "rule_id": "P9_VERIFICATION_ACTOR_KIND",
                        "detail": f"{path}: verification event '{ve_id}' has invalid actor '{actor}'",
                    })
                if "verified_value" in ve and ve.get("verified_value") != attr.get("value"):
                    violations.append({
                        "rule_id": "P9_VERIFICATION_VALUE_MISMATCH",
                        "detail": f"{path}: Attr value does not match verification event '{ve_id}' verified_value",
                    })
                if actor_kind == "T1_RECORD" and hasattr(store, "get_evidence"):
                    basis_ids = ve.get("basis_evidence_ids") or []
                    basis_tiers = [
                        (store.get_evidence(bid) or {}).get("evidence_tier")
                        for bid in basis_ids
                    ]
                    if "T1" not in basis_tiers:
                        violations.append({
                            "rule_id": "P9_VERIFICATION_T1_REQUIRED",
                            "detail": f"{path}: T1_RECORD verification event '{ve_id}' lacks stored T1 evidence",
                        })

    if schema_ref == "OptionAssessment":
        _check_option_assessment(instance, violations, store=store)
    elif schema_ref == "FinalRecommendation":
        _check_final_recommendation(instance, violations, store=store)
    elif schema_ref == "VerificationEvent":
        actor_kind = (instance.get("actor") or {}).get("kind")
        if actor_kind not in ("HUMAN", "T1_RECORD"):
            violations.append({
                "rule_id": "P9_VERIFICATION_ACTOR_KIND",
                "detail": f"VerificationEvent actor.kind must be HUMAN or T1_RECORD (got {actor_kind})",
            })
    elif schema_ref == "TransferAuthorization":
        for idx, app in enumerate(instance.get("approvals") or []):
            if isinstance(app, dict) and app.get("status") in ("GRANTED", "CONDITIONAL"):
                doc_id = app.get("document_id")
                if store is not None and doc_id and hasattr(store, "get_document"):
                    doc = store.get_document(doc_id)
                    if doc is None:
                        violations.append({
                            "rule_id": "P9_GRANTED_APPROVAL_DOCUMENT_EXISTS",
                            "detail": f"/approvals/{idx}: document_id '{doc_id}' not found in store",
                        })
                    elif doc.get("doc_type") == "DRAFT_DOCUMENT" or doc.get("tier") in ("T3", "T4"):
                        violations.append({
                            "rule_id": "P9_NO_PASS_ON_T3_T4",
                            "detail": f"/approvals/{idx}: document_id '{doc_id}' is {doc.get('doc_type')} ({doc.get('tier')}), cannot grant authorization",
                        })

    # Store-backed evidence ID resolution check (P9.5)
    if store is not None and hasattr(store, "evidence_exists"):
        for ev_id in sorted(_collect_evidence_ids(instance)):
            if not store.evidence_exists(ev_id):
                violations.append({
                    "rule_id": "P9_EVIDENCE_IDS_RESOLVE",
                    "detail": f"Evidence ID '{ev_id}' does not resolve in store",
                })

    return violations


def validate_schema(
    schema_ref: str,
    instance: Any,
    run_invariants: bool = True,
    store: Any = None,
) -> dict[str, Any]:
    """Validate `instance` against `#/$defs/{schema_ref}` and optional cross-record invariants.

    Matches the Part 5 F5 `validate_schema` contract:
    returns `{valid, errors, invariant_violations}`.
    """
    errors: list[dict[str, str]] = []
    invariant_violations: list[dict[str, str]] = []

    try:
        schema = get_def_schema(schema_ref)
    except KeyError as exc:
        return {
            "valid": False,
            "errors": [{"path": "/", "problem": str(exc)}],
            "invariant_violations": [],
        }

    validator = Draft202012Validator(schema, format_checker=_FORMAT_CHECKER)
    for err in sorted(validator.iter_errors(instance), key=lambda e: list(e.path)):
        errors.append({
            "path": _format_path(err.path),
            "problem": err.message,
        })

    if run_invariants:
        invariant_violations = _run_invariants(schema_ref, instance, store=store)

    return {
        "valid": len(errors) == 0 and len(invariant_violations) == 0,
        "errors": errors,
        "invariant_violations": invariant_violations,
    }
