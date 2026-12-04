"""Provider-neutral adapter and record/replay tests (fully offline)."""
from __future__ import annotations

import pytest

from buildcycle.contracts.models import AgentResult
from buildcycle.llm.adapter import (
    LLMAdapterError,
    LLMConfig,
    MockLLMAdapter,
    RecordingAdapter,
    ReplayAdapter,
    ReplayCorpus,
    build_adapter,
    make_model_call,
    replay_key,
)
from buildcycle.mcp_server.dispatcher import Dispatcher
from buildcycle.mcp_server.registry import register_dev2_tools
from tests.conftest import request


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("BC_LLM_PROVIDER", "openai")
    monkeypatch.setenv("BC_LLM_MODEL", "gpt-test")
    monkeypatch.setenv("BC_LLM_API_KEY_ENV", "MY_KEY")
    monkeypatch.setenv("BC_LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("BC_LLM_TEMPERATURE", "0.2")
    monkeypatch.setenv("BC_LLM_RECORD_MODE", "true")
    cfg = LLMConfig.from_env(prefix="BC_LLM_")
    assert cfg.provider == "openai"
    assert cfg.model == "gpt-test"
    assert cfg.api_key_env == "MY_KEY"
    assert cfg.base_url == "https://example.invalid/v1"
    assert cfg.temperature == pytest.approx(0.2)
    assert cfg.record_mode is True


def test_replay_key_is_stable_and_prompt_sensitive():
    req = {"agent_id": "assess_condition", "task_id": "t"}
    a = replay_key("prompt-a", req)
    b = replay_key("prompt-a", dict(req))
    c = replay_key("prompt-b", req)
    assert a == b
    assert a != c


def test_build_adapter_selects_provider(tmp_path):
    mock = build_adapter(LLMConfig(provider="mock", model="m"))
    assert isinstance(mock, MockLLMAdapter)
    replay = build_adapter(LLMConfig(provider="replay", model="m", replay_dir=str(tmp_path)))
    assert isinstance(replay, ReplayAdapter)


@pytest.mark.asyncio
async def test_replay_missing_recording_is_a_visible_failure(tmp_path):
    adapter = ReplayAdapter(LLMConfig(provider="replay", model="m", replay_dir=str(tmp_path)))
    with pytest.raises(LLMAdapterError) as exc:
        await adapter.complete_json(system_prompt="p", user_message="u", request={"agent_id": "assess_condition"})
    assert exc.value.retryable is False
    assert "No replay recording" in str(exc.value)


@pytest.mark.asyncio
async def test_recording_then_replay_roundtrip(tmp_path):
    request_obj = {"agent_id": "analyse_procurement", "task_id": "t", "x": 1}
    response = {"task_id": "t", "status": "COMPLETE", "payload": {"ok": True}}
    corpus_path = tmp_path / "corpus.json"
    recorder = RecordingAdapter(
        MockLLMAdapter(response=response), corpus_path=corpus_path
    )
    recorded = await recorder.complete_json(system_prompt="sys", user_message="u", request=request_obj)
    assert recorded == response
    assert corpus_path.exists()

    corpus = ReplayCorpus.load(corpus_path)
    replay = ReplayAdapter(corpus=corpus)
    replayed = await replay.complete_json(system_prompt="sys", user_message="u", request=request_obj)
    assert replayed == response


@pytest.mark.asyncio
async def test_wrapper_live_path_records_and_replays_identical_result(env, tmp_path):
    """Drive the real wrapper with a model adapter, then replay it offline."""
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=["QUO-001"],
        equipment_ids=[],
        project_ids=[],
        idempotency_key="idem-replay-0001",
    )
    def canonical(value: dict) -> dict:
        return AgentResult.model_validate(value).model_dump(mode="json")

    expected = canonical(await env.invoke("analyse_procurement", req, caller="orchestrator"))
    assert expected["status"] == "COMPLETE"

    corpus = ReplayCorpus()
    recorder = RecordingAdapter(
        MockLLMAdapter(response=expected),
        corpus=corpus,
        corpus_path=tmp_path / "corpus.json",
    )

    live = Dispatcher()
    register_dev2_tools(live, store=env.store, model_call=make_model_call(recorder))
    live_result = await live.invoke(
        "analyse_procurement", {**req, "_use_wrapper": True}, caller="orchestrator"
    )
    assert canonical(live_result) == expected
    assert len(corpus.records) == 1

    offline = Dispatcher()
    register_dev2_tools(
        offline, store=env.store, model_call=make_model_call(ReplayAdapter(corpus=corpus))
    )
    replayed = await offline.invoke(
        "analyse_procurement", {**req, "_use_wrapper": True}, caller="orchestrator"
    )
    assert canonical(replayed) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("agent_id", "overrides"),
    [
        (
            "discover_assets",
            {
                "constraints": {
                    "as_of_date": "2026-12-01",
                    "demand_filter": {"equipment_class": "TRANSFORMER"},
                }
            },
        ),
        ("assess_interoperability", {}),
        ("assess_condition", {"option_type": "REFURBISH_AND_REUSE"}),
        ("assess_transfer_authorization", {"option_type": "TRANSFER_AND_REUSE"}),
        (
            "analyse_procurement",
            {
                "option_type": "PROCURE_NEW",
                "quotation_ids": ["QUO-001"],
                "equipment_ids": [],
                "project_ids": [],
            },
        ),
    ],
)
async def test_each_specialist_records_and_replays_identically(env, agent_id, overrides, tmp_path):
    """Record every specialist once, then replay it offline with no model."""

    def canonical(value: dict) -> dict:
        return AgentResult.model_validate(value).model_dump(mode="json")

    req = request(agent_id, **overrides)
    expected = canonical(await env.invoke(agent_id, req, caller="orchestrator"))
    assert expected["agent_id"] == agent_id

    corpus = ReplayCorpus()
    recorder = RecordingAdapter(
        MockLLMAdapter(response=expected),
        corpus=corpus,
        corpus_path=tmp_path / f"{agent_id}.json",
    )

    live = Dispatcher()
    register_dev2_tools(live, store=env.store, model_call=make_model_call(recorder))
    live_result = await live.invoke(agent_id, {**req, "_use_wrapper": True}, caller="orchestrator")
    assert canonical(live_result) == expected
    assert len(corpus.records) == 1

    offline = Dispatcher()
    register_dev2_tools(offline, store=env.store, model_call=make_model_call(ReplayAdapter(corpus=corpus)))
    replayed = await offline.invoke(agent_id, {**req, "_use_wrapper": True}, caller="orchestrator")
    assert canonical(replayed) == expected


@pytest.mark.asyncio
async def test_wrapper_retries_once_then_reports_model_output_invalid(env):
    """Malformed output is retried exactly once, then fails with MODEL_OUTPUT_INVALID."""
    calls = {"n": 0}

    def responder(_request):
        calls["n"] += 1
        return {"task_id": "wrong", "agent_id": "analyse_procurement"}

    adapter = MockLLMAdapter(responder=responder)
    d = Dispatcher()
    register_dev2_tools(d, store=env.store, model_call=make_model_call(adapter))
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=[],
        equipment_ids=[],
        project_ids=[],
        idempotency_key="idem-invalid-0001",
    )
    result = await d.invoke("analyse_procurement", {**req, "_use_wrapper": True}, caller="orchestrator")
    assert result["status"] == "FAILED"
    assert result["errors"][0]["error_code"] == "MODEL_OUTPUT_INVALID"
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_wrapper_accepts_corrected_retry(env):
    """First output is invalid, the retry is valid: exactly one retry succeeds."""
    req = request(
        "analyse_procurement",
        option_type="PROCURE_NEW",
        quotation_ids=["QUO-001"],
        equipment_ids=[],
        project_ids=[],
        idempotency_key="idem-retry-ok-0001",
    )
    good = await env.invoke("analyse_procurement", req, caller="orchestrator")
    calls = {"n": 0}

    def responder(_request):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"task_id": "wrong"}
        return good

    adapter = MockLLMAdapter(responder=responder)
    d = Dispatcher()
    register_dev2_tools(d, store=env.store, model_call=make_model_call(adapter))
    result = await d.invoke("analyse_procurement", {**req, "_use_wrapper": True}, caller="orchestrator")
    assert calls["n"] == 2
    assert result["status"] == "COMPLETE"


def test_prompt_files_contain_canonical_agent_headers():
    from pathlib import Path

    expected = {
        "prompts/agent1_discover.md": "AGENT 1: CROSS-SITE ASSET DISCOVERY",
        "prompts/agent2_interop.md": "AGENT 2: TECHNICAL INTEROPERABILITY",
        "prompts/agent3_condition.md": "AGENT 3: EQUIPMENT CONDITION & REUSE READINESS",
        "prompts/agent4_authorization.md": "AGENT 4: OWNERSHIP & TRANSFER AUTHORIZATION",
        "prompts/agent5_procurement.md": "AGENT 5: PROCUREMENT & BID INTELLIGENCE",
    }
    for path, header in expected.items():
        text = Path(path).read_text(encoding="utf-8")
        assert header in text
        assert "Stub for Dev 2" not in text
