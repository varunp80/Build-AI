"""Genuine end-to-end integration tests for unified FastAPI workspace + multi-agent backend."""
from __future__ import annotations

from fastapi.testclient import TestClient

from buildcycle.api.main import app
from buildcycle.mcp_server.registry import AGENT_RUNNERS


def test_workspace_bootstrap_project_leftover_and_requirement_calculation(tmp_path, monkeypatch):
    db_path = tmp_path / "workspace_test.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # 1. Health + Bootstrap seeded state
        h = client.get("/api/v1/health")
        assert h.status_code == 200
        assert h.json()["status"] == "healthy"

        boot = client.get("/api/v1/workspace/bootstrap")
        assert boot.status_code == 200
        data = boot.json()
        assert len(data["projects"]) >= 4
        assert {agent["id"] for agent in data["agents"]} == set(AGENT_RUNNERS)
        assert len(data["agents"]) == 8
        assert all(agent["status"] == "Registered" for agent in data["agents"])
        assert all(agent["successRate"] is None for agent in data["agents"])
        assert all(agent["lastExecution"] is None for agent in data["agents"])

        # 2. Seeded Project Alpha has 40 bags leftover Cement -> 500 required = 460 purchase
        calc_initial = client.post(
            "/api/v1/materials/calculate",
            json={
                "items": [{"name": "Cement", "required": 500, "unit": "bags"}],
                "useStoreStock": False,
            },
        )
        assert calc_initial.status_code == 200
        cement_row = calc_initial.json()["items"][0]
        assert cement_row["availableLeftover"] == 40.0
        assert cement_row["recommendedNewPurchase"] == 460.0

        # 3. Create new project & mark completed with 40 more bags verified Cement leftover
        create_resp = client.post(
            "/api/v1/projects",
            json={
                "name": "Site North Annex",
                "location": "Dewas, MP",
                "area": 1800,
                "floors": 2,
                "constructionType": "Residential",
                "expectedCompletion": "2026-11-30",
            },
        )
        assert create_resp.status_code == 200
        proj = create_resp.json()["project"]
        assert proj["name"] == "Site North Annex"

        leftover_resp = client.post(
            f"/api/v1/projects/{proj['id']}/leftover",
            json={
                "markCompleted": True,
                "items": [
                    {
                        "name": "Cement",
                        "unit": "bags",
                        "grade": "OPC 53",
                        "leftoverQty": 40,
                        "consumedQty": 380,
                        "conditionStatus": "READY_FOR_REUSE",
                        "physicalVerified": True,
                        "authorizationGranted": True,
                        "verifierName": "Site Engineer",
                        "issuerName": "Project Director",
                    }
                ],
            },
        )
        assert leftover_resp.status_code == 200
        updated_proj = leftover_resp.json()["project"]
        assert updated_proj["status"] == "completed"
        assert updated_proj["progress"] == 100

        # 4. Now Project Beta requiring 500 bags should see 80 bags leftover -> 420 new purchase
        calc_after = client.post(
            "/api/v1/materials/calculate",
            json={
                "items": [{"name": "Cement", "required": 500, "unit": "bags"}],
                "useStoreStock": False,
            },
        )
        assert calc_after.status_code == 200
        cement_after = calc_after.json()["items"][0]
        assert cement_after["availableLeftover"] == 80.0
        assert cement_after["recommendedNewPurchase"] == 420.0

        # 5. Historical & Waste analysis endpoints work against SQLite projects/materials
        hist = client.post(
            "/api/v1/historical/analyse",
            json={"area": 2500, "constructionType": "Residential"},
        )
        assert hist.status_code == 200
        assert len(hist.json()["materials"]) >= 5

        waste = client.get("/api/v1/waste/analyse")
        assert waste.status_code == 200
        assert isinstance(waste.json()["records"], list)


def test_workspace_ai_workflow_and_safety_gate_enforcement(tmp_path, monkeypatch):
    db_path = tmp_path / "workspace_gates.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # 1. Run genuine 5-agent orchestrator workflow (Scenario A)
        wf_a = client.post("/api/v1/workflows/run", json={})
        assert wf_a.status_code == 200
        body_a = wf_a.json()
        rec_a = body_a["recommendation"]
        assert rec_a["decision"] == "TRANSFER_AND_REUSE"
        assert rec_a["option_assessments"][0]["tier"] == "CLEARED"
        assert len(body_a["agentRuns"]) >= 5
        assert len(body_a["resolvedEvidence"]) > 0

        # 2. Run Scenario B (physical verification missing -> UNRESOLVED G1 -> INSUFFICIENT_INFORMATION)
        wf_b = client.post("/api/v1/workflows/run", json={"scenario": "B"})
        assert wf_b.status_code == 200
        rec_b = wf_b.json()["recommendation"]
        assert rec_b["decision"] == "INSUFFICIENT_INFORMATION"
        ws_rec_b = wf_b.json()["workspaceRecommendation"]

        # 3. Approving an UNRESOLVED/CONDITIONAL recommendation MUST be blocked with HTTP 409
        block_rec = client.post(
            f"/api/v1/recommendations/{ws_rec_b['id']}/decision",
            json={"decision": "approved"},
        )
        assert block_rec.status_code == 409

        # Approving the CLEARED Scenario A recommendation succeeds
        ws_rec_a = body_a["workspaceRecommendation"]
        allow_rec = client.post(
            f"/api/v1/recommendations/{ws_rec_a['id']}/decision",
            json={"decision": "approved", "note": "Verified all G1-G4 + C passes"},
        )
        assert allow_rec.status_code == 200
        assert allow_rec.json()["recommendation"]["status"] == "approved"

        # 4. Recovery Safety Gate: unverified Project Zeta Steel cannot be approved (409)
        matches = client.get("/api/v1/recovery/matches").json()["matches"]
        steel_match = next(m for m in matches if m["material"] == "Steel")
        assert steel_match["gates"]["G1_AVAILABILITY"] == "UNRESOLVED"
        assert steel_match["gates"]["G4_AUTHORIZATION"] == "UNRESOLVED"

        blocked = client.post(
            f"/api/v1/recovery/matches/{steel_match['id']}/decide",
            json={"decision": "approved"},
        )
        assert blocked.status_code == 409

        # 5. Record T1 physical verification + T2 transfer authorization -> evidence resolves & transfer allowed
        verif = client.post(
            f"/api/v1/recovery/items/{steel_match['source']['id']}/verify",
            json={
                "verifierName": "Rajesh Sharma",
                "conditionStatus": "READY_FOR_REUSE",
                "physicalVerified": True,
                "grantAuthorization": True,
                "authorizationIssuer": "Plant Director",
            },
        )
        assert verif.status_code == 200
        item_ev_ids = verif.json()["item"]["evidenceIds"]
        assert len(item_ev_ids) >= 2

        # Evidence is retrievable via canonical Dev 1 evidence API
        ev_detail = client.get(f"/api/v1/evidence/{item_ev_ids[0]}")
        assert ev_detail.status_code == 200

        approved = client.post(
            f"/api/v1/recovery/matches/{steel_match['id']}/decide",
            json={"decision": "approved", "note": "T1 inspection + T2 release verified"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"

        # 6. Supplier comparison ranks suppliers deterministically in backend
        cmp_resp = client.post(
            "/api/v1/suppliers/compare",
            json={"material": "cement", "quantity": 460},
        )
        assert cmp_resp.status_code == 200
        cmp_data = cmp_resp.json()
        assert cmp_data["quantity"] == 460
        assert len(cmp_data["ranked"]) >= 2
        assert cmp_data["recommended"]["total"] >= cmp_data["cheapest"]["total"]


def test_material_calculation_edge_cases_and_safety_rules(tmp_path, monkeypatch):
    """Verify Phase 6 rules: zero/greater leftover, reserved stock, unusable exclusion, units, 422."""
    db_path = tmp_path / "workspace_calc_rules.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # 1. Zero leftover for unique material -> full purchase required
        r_zero = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Bitumen", "required": 100, "unit": "drums"}], "useStoreStock": False},
        )
        assert r_zero.status_code == 200
        assert r_zero.json()["items"][0]["usableLeftover"] == 0.0
        assert r_zero.json()["items"][0]["recommendedNewPurchase"] == 100.0

        # 2. Leftover > requirement (Cement verified leftover=40, req=25 -> purchase=0, usable=25)
        r_excess = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Cement", "required": 25, "unit": "bags"}], "useStoreStock": False},
        )
        assert r_excess.status_code == 200
        assert r_excess.json()["items"][0]["usableLeftover"] == 25.0
        assert r_excess.json()["items"][0]["recommendedNewPurchase"] == 0.0

        # 3. Unverified Steel (120 kg, physical_verified=0) MUST NOT be counted as usable leftover
        r_unv = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Steel", "required": 450, "unit": "kg"}], "useStoreStock": False},
        )
        assert r_unv.status_code == 200
        st_row = r_unv.json()["items"][0]
        assert st_row["usableLeftover"] == 0.0
        assert st_row["unverifiedLeftover"] == 120.0
        assert st_row["recommendedNewPurchase"] == 450.0

        # 4. NOT_RECOMMENDED leftover MUST be excluded from usable stock
        proj = client.post(
            "/api/v1/projects",
            json={"name": "Damaged Yard", "location": "Indore", "area": 1200, "floors": 1},
        ).json()["project"]
        client.post(
            f"/api/v1/projects/{proj['id']}/leftover",
            json={
                "markCompleted": True,
                "items": [{
                    "name": "Copper Cable",
                    "unit": "meters",
                    "leftoverQty": 200,
                    "conditionStatus": "NOT_RECOMMENDED",
                    "physicalVerified": True,
                    "authorizationGranted": True,
                }],
            },
        )
        r_dmg = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Copper Cable", "required": 300, "unit": "meters"}], "useStoreStock": False},
        )
        assert r_dmg.status_code == 200
        dmg_row = r_dmg.json()["items"][0]
        assert dmg_row["usableLeftover"] == 0.0
        assert dmg_row["unusableLeftover"] == 200.0
        assert dmg_row["recommendedNewPurchase"] == 300.0

        # 5. Reserved stock MUST be excluded when useStoreStock=True
        client.post(
            "/api/v1/materials",
            json={
                "name": "Special Epoxy",
                "unit": "litres",
                "purchased": 100,
                "available": 100,
                "reserved": 60,
                "leftover": 0,
                "required": 120,
                "rate": 200,
            },
        )
        r_res = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Special Epoxy", "required": 120, "unit": "litres"}], "useStoreStock": True},
        )
        assert r_res.status_code == 200
        ep_row = r_res.json()["items"][0]
        assert ep_row["reservedExcluded"] == 60.0
        assert ep_row["storeAvailable"] == 40.0
        assert ep_row["usableLeftover"] == 40.0
        assert ep_row["recommendedNewPurchase"] == 80.0

        # 6. Incompatible unit mismatch (Cement leftover is in bags, request asks in kg -> NOT subtracted)
        r_unit = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Cement", "required": 500, "unit": "kg"}], "useStoreStock": False},
        )
        assert r_unit.status_code == 200
        assert r_unit.json()["items"][0]["usableLeftover"] == 0.0
        assert r_unit.json()["items"][0]["recommendedNewPurchase"] == 500.0

        # 7. Negative required quantity -> 422
        r_neg = client.post(
            "/api/v1/materials/calculate",
            json={"items": [{"name": "Cement", "required": -10, "unit": "bags"}]},
        )
        assert r_neg.status_code == 422


def test_api_validation_string_gates_and_atomic_transfers(tmp_path, monkeypatch):
    """Verify whitespace validation, 404 handling, string gate blocks, and duplicate transfer prevention."""
    db_path = tmp_path / "workspace_validation.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # Whitespace-only project name -> 422
        r_ws = client.post("/api/v1/projects", json={"name": "   ", "location": "Indore", "area": 1000})
        assert r_ws.status_code == 422

        # Missing resources -> 404
        assert client.get("/api/v1/projects/nonexistent-id").status_code == 404
        assert client.post("/api/v1/recommendations/nonexistent-rec/decision", json={"decision": "approved"}).status_code == 404

        # String-valued gates on manually created recommendation MUST block approval with 409
        rec_created = client.post(
            "/api/v1/recommendations",
            json={
                "title": "Investigate cement variance",
                "type": "Waste",
                "gates": {"G1_AVAILABILITY": "UNRESOLVED", "G3_CONDITION": "PASS"},
            },
        )
        assert rec_created.status_code == 200
        rec_obj = rec_created.json()["recommendation"]
        assert rec_obj["optionTier"] == "CONDITIONAL"

        blk = client.post(f"/api/v1/recommendations/{rec_obj['id']}/decision", json={"decision": "approved"})
        assert blk.status_code == 409

        # Double-transfer prevention on cleared match
        matches = client.get("/api/v1/recovery/matches").json()["matches"]
        cement_match = next(m for m in matches if m["material"] == "Cement")
        first = client.post(f"/api/v1/recovery/matches/{cement_match['id']}/decide", json={"decision": "approved"})
        assert first.status_code == 200
        # Match is now consumed (40 bags - 40 = 0), second attempt returns 404 (not in open matches)
        second = client.post(f"/api/v1/recovery/matches/{cement_match['id']}/decide", json={"decision": "approved"})
        assert second.status_code == 404


def test_complete_e2e_lifecycle_and_restart_persistence(tmp_path, monkeypatch):
    """Phase 8 lifecycle: Project A -> leftover -> Project B -> calc -> 5 agents -> restart DB verify."""
    db_path = tmp_path / "workspace_persist.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # Step 1-2: Create Project A with purchased material
        pa = client.post(
            "/api/v1/projects",
            json={
                "name": "Phase 8 Project A",
                "location": "Ujjain, MP",
                "area": 2000,
                "floors": 2,
                "materials": [{"name": "RapidCement", "unit": "bags", "purchased": 500, "available": 100, "required": 500, "rate": 380}],
            },
        ).json()["project"]
        assert pa["materials"][0]["purchased"] == 500

        # Step 3-4: Complete Project A & record 40 bags verified leftover
        client.post(
            f"/api/v1/projects/{pa['id']}/leftover",
            json={
                "markCompleted": True,
                "items": [{
                    "name": "RapidCement",
                    "unit": "bags",
                    "grade": "OPC 53",
                    "leftoverQty": 40,
                    "consumedQty": 460,
                    "conditionStatus": "READY_FOR_REUSE",
                    "physicalVerified": True,
                    "authorizationGranted": True,
                }],
            },
        )

        # Step 5-8: Create Project B needing 500 bags -> calculate 40 usable + 460 additional purchase
        pb = client.post(
            "/api/v1/projects",
            json={
                "name": "Phase 8 Project B",
                "location": "Bhopal, MP",
                "area": 2400,
                "floors": 2,
                "materials": [{"name": "RapidCement", "unit": "bags", "available": 0, "required": 500, "rate": 380}],
            },
        ).json()["project"]

        calc = client.post(
            "/api/v1/materials/calculate",
            json={"projectId": pb["id"], "useStoreStock": False},
        ).json()["items"][0]
        assert calc["required"] == 500.0
        assert calc["availableLeftover"] == 40.0
        assert calc["recommendedNewPurchase"] == 460.0

        # Step 9-11: Run all 5 specialist agents & approve CLEARED recommendation
        wf = client.post("/api/v1/workflows/run", json={}).json()
        assert wf["recommendation"]["decision"] == "TRANSFER_AND_REUSE"
        rec_id = wf["workspaceRecommendation"]["id"]
        assert client.post(f"/api/v1/recommendations/{rec_id}/decision", json={"decision": "approved"}).status_code == 200

    # Step 12-13: Re-open FastAPI app against same SQLite database (restart persistence check)
    with TestClient(app) as client2:
        pa_after = client2.get(f"/api/v1/projects/{pa['id']}").json()
        assert pa_after["status"] == "completed"
        pb_after = client2.get(f"/api/v1/projects/{pb['id']}").json()
        assert pb_after["name"] == "Phase 8 Project B"
        recs_after = client2.get("/api/v1/recommendations").json()["recommendations"]
        assert any(r["id"] == rec_id and r["status"] == "approved" for r in recs_after)


def test_production_cors_and_root_health_endpoints(tmp_path, monkeypatch):
    """Verify root/health endpoints and CORS headers for production Vercel origins."""
    db_path = tmp_path / "workspace_cors.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")
    vercel_origin = "https://buildcycle-ai3-6fxfuzgeu-build-ai6.vercel.app"

    with TestClient(app) as client:
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert root_resp.json()["status"] == "healthy"

        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["status"] == "healthy"

        preflight = client.options(
            "/api/v1/workspace/bootstrap",
            headers={
                "Origin": vercel_origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == vercel_origin
        assert preflight.headers.get("access-control-allow-credentials") == "true"

        actual = client.get("/api/v1/workspace/bootstrap", headers={"Origin": vercel_origin})
        assert actual.status_code == 200
        assert actual.headers.get("access-control-allow-origin") == vercel_origin


def test_manual_recommendation_requires_gate_evidence_before_approval(tmp_path, monkeypatch):
    """Ungated manual/demo recommendations must not bypass the 409 safety gate."""
    db_path = tmp_path / "workspace_ungated.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        created = client.post(
            "/api/v1/recommendations",
            json={"title": "Demo — ungated draft", "type": "Material"},
        )
        assert created.status_code == 200
        rec = created.json()["recommendation"]
        assert rec["optionTier"] is None

        blocked = client.post(
            f"/api/v1/recommendations/{rec['id']}/decision",
            json={"decision": "approved"},
        )
        assert blocked.status_code == 409
        assert "no recorded gate evidence" in blocked.json()["detail"].lower()

        # Rejection and review remain available for ungated drafts.
        reviewed = client.post(
            f"/api/v1/recommendations/{rec['id']}/decision",
            json={"decision": "review", "note": "Needs gate evidence"},
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["recommendation"]["status"] == "review"


def test_workflow_agent_runs_are_scoped_to_current_execution(tmp_path, monkeypatch):
    """Each /workflows/run response must only include agentRuns from that execution."""
    db_path = tmp_path / "workspace_scoped_runs.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    expected_keys = {"run_id", "agent_id", "status", "started_at", "finished_at"}

    with TestClient(app) as client:
        first = client.post("/api/v1/workflows/run", json={})
        assert first.status_code == 200
        first_runs = first.json()["agentRuns"]
        assert len(first_runs) >= 8
        assert {r["agent_id"] for r in first_runs} == set(AGENT_RUNNERS)
        assert all(set(r.keys()) == expected_keys for r in first_runs)
        first_ids = {r["run_id"] for r in first_runs}

        # Interleave a standalone specialist call so unrelated runs sit between workflows.
        risk_res = client.post("/api/v1/risk/assess", json={"projectIds": ["prj-beta"]})
        assert risk_res.status_code == 200

        second = client.post("/api/v1/workflows/run", json={})
        assert second.status_code == 200
        second_runs = second.json()["agentRuns"]
        assert len(second_runs) >= 8
        assert {r["agent_id"] for r in second_runs} == set(AGENT_RUNNERS)
        assert all(set(r.keys()) == expected_keys for r in second_runs)
        second_ids = {r["run_id"] for r in second_runs}

        assert first_ids.isdisjoint(second_ids)

        # Scenario runs in isolated temp DBs must also return only their own run rows.
        sc_res = client.post("/api/v1/workflows/run", json={"scenario": "B"})
        assert sc_res.status_code == 200
        sc_runs = sc_res.json()["agentRuns"]
        assert len(sc_runs) > 0
        assert all(set(r.keys()) == expected_keys for r in sc_runs)


def test_direct_recommendation_cannot_self_certify_pass_gates(tmp_path, monkeypatch):
    """Direct POST /api/v1/recommendations callers must not bypass gate provenance checks."""
    import json
    import sqlite3

    db_path = tmp_path / "workspace_provenance.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # Obtain one real stored evidence ID from a genuine workflow run.
        wf = client.post("/api/v1/workflows/run", json={}).json()
        real_ev_id = wf["resolvedEvidence"][0]["evidence_id"]

        # 1. String-valued synthetic PASS gates with no evidence -> UNVERIFIED, approve 409.
        r1 = client.post(
            "/api/v1/recommendations",
            json={
                "title": "Synthetic string PASS",
                "type": "Procurement",
                "gates": {"G1_AVAILABILITY": "PASS"},
            },
        )
        assert r1.status_code == 200
        rec1 = r1.json()["recommendation"]
        assert rec1["optionTier"] == "UNVERIFIED"
        b1 = client.post(f"/api/v1/recommendations/{rec1['id']}/decision", json={"decision": "approved"})
        assert b1.status_code == 409
        assert "unverified" in b1.json()["detail"].lower()

        # 2. Dict-valued PASS gate with fabricated evidence ID -> UNVERIFIED, approve 409.
        r2 = client.post(
            "/api/v1/recommendations",
            json={
                "title": "Synthetic fake EV PASS",
                "type": "Recovery",
                "gates": {"G1_AVAILABILITY": {"status": "PASS", "evidence_ids": ["EV-FAKE-999"]}},
            },
        )
        assert r2.status_code == 200
        rec2 = r2.json()["recommendation"]
        assert rec2["optionTier"] == "UNVERIFIED"
        b2 = client.post(f"/api/v1/recommendations/{rec2['id']}/decision", json={"decision": "approved"})
        assert b2.status_code == 409

        # 3. Direct POST referencing a real EV-* ID still lacks orchestrator provenance -> 409.
        r3 = client.post(
            "/api/v1/recommendations",
            json={
                "title": "Direct POST with real EV ID",
                "type": "Recovery",
                "gates": {"G1_AVAILABILITY": {"status": "PASS", "evidence_ids": [real_ev_id]}},
                "evidenceIds": [real_ev_id],
            },
        )
        assert r3.status_code == 200
        rec3 = r3.json()["recommendation"]
        assert rec3["optionTier"] == "UNVERIFIED"
        b3 = client.post(f"/api/v1/recommendations/{rec3['id']}/decision", json={"decision": "approved"})
        assert b3.status_code == 409

        # 4. Defense in depth: even if a DB row is tampered to CLEARED + raw_recommendation_json,
        # missing or unknown per-gate evidence IDs must still block approval with 409.
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "UPDATE workspace_recommendations SET option_tier = 'CLEARED', raw_recommendation_json = ? WHERE id = ?",
            (json.dumps({"recommendation_id": rec2["id"]}), rec2["id"]),
        )
        conn.execute(
            "UPDATE workspace_recommendations SET option_tier = 'CLEARED' WHERE id = ?",
            (rec1["id"],),
        )
        conn.commit()
        conn.close()

        t1 = client.post(f"/api/v1/recommendations/{rec1['id']}/decision", json={"decision": "approved"})
        assert t1.status_code == 409
        assert "orchestrator" in t1.json()["detail"].lower()

        t2 = client.post(f"/api/v1/recommendations/{rec2['id']}/decision", json={"decision": "approved"})
        assert t2.status_code == 409
        assert "ev-fake-999" in t2.json()["detail"].lower()

        # 5. Unknown gate status must classify as CONDITIONAL and block approval with 409.
        r5 = client.post(
            "/api/v1/recommendations",
            json={
                "title": "Unknown gate status",
                "type": "Waste",
                "gates": {"G1_AVAILABILITY": "MAYBE"},
            },
        )
        assert r5.status_code == 200
        rec5 = r5.json()["recommendation"]
        assert rec5["optionTier"] == "CONDITIONAL"
        assert client.post(f"/api/v1/recommendations/{rec5['id']}/decision", json={"decision": "approved"}).status_code == 409

        # Human review and reject remain available.
        assert client.post(
            f"/api/v1/recommendations/{rec1['id']}/decision",
            json={"decision": "review", "note": "Requires orchestrator evaluation"},
        ).status_code == 200
        assert client.post(
            f"/api/v1/recommendations/{rec2['id']}/decision",
            json={"decision": "rejected", "note": "Invalid evidence reference"},
        ).status_code == 200


def test_bootstrap_and_health_never_expose_database_credentials(tmp_path, monkeypatch):
    """Bootstrap and health endpoints must return safe db metadata and never leak URLs, hosts, users, or passwords."""
    import json
    from backend.app.database.connection import safe_database_metadata

    secret_pg_url = "postgresql://secret_user:super_secret_pw_123@ep-secret-host.us-east-1.aws.neon.tech/neondb?sslmode=require"
    pg_meta = safe_database_metadata(secret_pg_url)
    assert pg_meta == {"db_backend": "PostgreSQL", "db_name": "neondb"}

    sqlite_meta = safe_database_metadata(str(tmp_path / "buildcycle_app.db"))
    assert sqlite_meta == {"db_backend": "SQLite", "db_name": "buildcycle_app.db"}

    db_path = tmp_path / "workspace_redaction.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        # SQLite mode check
        health_sqlite = client.get("/api/v1/health")
        assert health_sqlite.status_code == 200
        hs_json = health_sqlite.json()
        assert hs_json["db_backend"] == "SQLite"
        assert hs_json["db_name"] == "workspace_redaction.db"
        assert hs_json["db_path"] == "workspace_redaction.db"

        boot_sqlite = client.get("/api/v1/workspace/bootstrap")
        assert boot_sqlite.status_code == 200
        bs_json = boot_sqlite.json()
        assert bs_json["dbBackend"] == "SQLite"
        assert bs_json["dbName"] == "workspace_redaction.db"
        assert bs_json["dbPath"] == "workspace_redaction.db"

        # Simulated PostgreSQL raw_store.db_path / app.state check
        from buildcycle.api.main import orchestrator as live_orch
        monkeypatch.setattr(live_orch.invoke.raw_store, "db_path", secret_pg_url)
        app.state.db_meta = pg_meta
        app.state.db_path = pg_meta["db_name"]

        boot_pg = client.get("/api/v1/workspace/bootstrap")
        assert boot_pg.status_code == 200
        bp_text = json.dumps(boot_pg.json())
        assert "super_secret_pw_123" not in bp_text
        assert "secret_user" not in bp_text
        assert "ep-secret-host.us-east-1.aws.neon.tech" not in bp_text
        assert "postgresql://" not in bp_text
        assert boot_pg.json()["dbBackend"] == "PostgreSQL"
        assert boot_pg.json()["dbName"] == "neondb"
        assert boot_pg.json()["dbPath"] == "neondb"

        health_pg = client.get("/api/v1/health")
        assert health_pg.status_code == 200
        hp_text = json.dumps(health_pg.json())
        assert "super_secret_pw_123" not in hp_text
        assert "secret_user" not in hp_text
        assert "ep-secret-host.us-east-1.aws.neon.tech" not in hp_text
        assert health_pg.json()["db_backend"] == "PostgreSQL"
        assert health_pg.json()["db_name"] == "neondb"
        assert health_pg.json()["db_path"] == "neondb"


def test_historical_analyse_accepts_bool_and_string_sample(tmp_path, monkeypatch):
    db_path = tmp_path / "historical_sample_types.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")

    with TestClient(app) as client:
        for sample_value in (False, True, "false", "residential"):
            resp = client.post(
                "/api/v1/historical/analyse",
                json={
                    "area": 2500,
                    "constructionType": "Residential",
                    "sample": sample_value,
                },
            )
            assert resp.status_code == 200
            body = resp.json()
            assert len(body["materials"]) >= 5
            assert len(body["comparableProjects"]) >= 1

        # Verify false and "false" behave identically (all completed projects considered)
        resp_false = client.post(
            "/api/v1/historical/analyse",
            json={"area": 2500, "constructionType": "Residential", "sample": False},
        )
        resp_str_false = client.post(
            "/api/v1/historical/analyse",
            json={"area": 2500, "constructionType": "Residential", "sample": "false"},
        )
        assert len(resp_false.json()["comparableProjects"]) == len(
            resp_str_false.json()["comparableProjects"]
        )


def test_seed_activity_uses_safe_runtime_database_backend(tmp_path):
    from backend.app.database.connection import open_database_connection
    from backend.app.database.migrations import init_db
    from buildcycle.api.workspace_service import _seed_workspace_tables

    db_path = tmp_path / "seed_activity_pg_label.db"
    init_db(db_path)
    conn = open_database_connection(db_path)
    try:
        _seed_workspace_tables(
            conn,
            db_path="postgresql://secret_user:secret_pw@ep-secret.neon.tech/neondb?sslmode=require",
        )

        row = conn.execute(
            "SELECT title, detail FROM workspace_activities WHERE id = 'act-init-1'"
        ).fetchone()
        assert row is not None
        assert row["title"] == "Workspace synchronized with PostgreSQL"
        assert "SQLite" not in row["title"]
        assert "secret_pw" not in row["title"]
        assert "ep-secret" not in row["title"]
    finally:
        conn.close()
