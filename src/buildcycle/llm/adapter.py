"""Provider-neutral LLM adapter interfaces.

Provider/model are runtime configuration.  Agent logic must not hardcode a
provider, an SDK or a wire format.  The only contract the wrapper relies on is
:meth:`LLMAdapter.complete_json`, which receives the assembled system prompt,
the request as a user message, and the parsed request object, and returns the
structured JSON object the model produced.

Three adapters are provided:

* :class:`MockLLMAdapter` - deterministic, for unit tests with no network.
* :class:`OpenAICompatibleAdapter` - a real adapter for any OpenAI-compatible
  ``/chat/completions`` endpoint (OpenAI, Azure-style proxies, local servers,
  most vendor gateways).  It requests ``response_format`` JSON and validates the
  content is a JSON object before returning it.
* :class:`ReplayAdapter` / :class:`RecordingAdapter` - offline replay and
  transcript recording keyed by ``hash(agent_id, prompt_hash, request_hash)``.

The key deliberately includes the prompt text, so changing a prompt invalidates
old recordings instead of silently passing a stale transcript.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

try:  # httpx is a declared dev/runtime dependency; keep the import soft.
    import httpx
except Exception:  # pragma: no cover - only hit when httpx genuinely absent
    httpx = None  # type: ignore[assignment]


DEFAULT_REPLAY_DIR = Path("fixtures/recordings")


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key_env: str | None = None
    base_url: str | None = None
    temperature: float = 0.0
    timeout_s: int = 60
    max_tokens: int = 4096
    replay_dir: str | None = None
    record_mode: bool = False

    @staticmethod
    def from_env(prefix: str = "BUILDCYCLE_LLM_") -> "LLMConfig":
        return LLMConfig(
            provider=os.getenv(f"{prefix}PROVIDER", "mock"),
            model=os.getenv(f"{prefix}MODEL", "mock-structured"),
            api_key_env=os.getenv(f"{prefix}API_KEY_ENV"),
            base_url=os.getenv(f"{prefix}BASE_URL"),
            temperature=float(os.getenv(f"{prefix}TEMPERATURE", "0")),
            timeout_s=int(os.getenv(f"{prefix}TIMEOUT_S", "60")),
            max_tokens=int(os.getenv(f"{prefix}MAX_TOKENS", "4096")),
            replay_dir=os.getenv(f"{prefix}REPLAY_DIR"),
            record_mode=os.getenv(f"{prefix}RECORD_MODE", "").strip().lower() in {"1", "true", "yes"},
        )

    def api_key(self) -> str | None:
        if not self.api_key_env:
            return None
        key = os.getenv(self.api_key_env)
        return key if key else None


@runtime_checkable
class LLMAdapter(Protocol):
    config: LLMConfig

    async def complete_json(
        self, *, system_prompt: str, user_message: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        ...


class LLMAdapterError(RuntimeError):
    """Raised when the adapter cannot produce a JSON object."""

    def __init__(self, message: str, *, provider: str = "", retryable: bool = True):
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


def _agent_id(request: dict[str, Any]) -> str:
    value = request.get("agent_id")
    return value if isinstance(value, str) else "unknown"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_hash(system_prompt: str) -> str:
    return _hash(system_prompt)


def request_hash(request: dict[str, Any]) -> str:
    return _hash(json.dumps(request, sort_keys=True, separators=(",", ":"), default=str))


def replay_key(system_prompt: str, request: dict[str, Any]) -> str:
    """Replay key: ``hash(agent_id, prompt_hash, request_hash)``."""
    material = f"{_agent_id(request)}:{prompt_hash(system_prompt)}:{request_hash(request)}"
    return _hash(material)


class MockLLMAdapter:
    """Deterministic adapter for tests/replay harness wiring.

    ``response`` may be a fixed object, or a callable taking the request.  When
    neither is configured the adapter returns an explicit invalid-by-default
    response so tests must opt in to a fixture instead of accidentally passing.
    """

    def __init__(
        self,
        config: LLMConfig | None = None,
        response: dict[str, Any] | None = None,
        responder: Any = None,
    ):
        self.config = config or LLMConfig(provider="mock", model="mock-structured")
        self.response = response or {}
        self.responder = responder
        self.calls: list[dict[str, Any]] = []

    async def complete_json(
        self, *, system_prompt: str, user_message: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        self.calls.append({"system_prompt": system_prompt, "user_message": user_message, "request": request})
        if self.responder is not None:
            out = self.responder(request)
            return json.loads(json.dumps(out))
        if self.response:
            return json.loads(json.dumps(self.response))
        return {
            "task_id": request.get("task_id"),
            "agent_id": request.get("agent_id"),
            "status": "FAILED",
            "data_origin": request.get("data_origin", "SYNTHETIC"),
            "gate_findings": [],
            "payload": {},
            "proposed_updates": [],
            "handoff_suggestions": [],
            "missing_information": [],
            "confidence_inputs": [],
            "errors": [
                {
                    "error_code": "MODEL_OUTPUT_INVALID",
                    "message": "MockLLMAdapter has no configured response",
                    "retryable": False,
                }
            ],
            "run_notes": "Mock adapter returned placeholder failure.",
        }


class OpenAICompatibleAdapter:
    """Real adapter for an OpenAI-compatible chat completions endpoint.

    Works with OpenAI, Azure OpenAI-style gateways, local vLLM/Ollama servers and
    most vendor aggregation layers.  Authentication uses the environment variable
    named by ``config.api_key_env`` so secrets never live in code or fixtures.
    """

    def __init__(self, config: LLMConfig, *, http_client: Any = None):
        self.config = config
        self._client = http_client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = self.config.api_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _endpoint(self) -> str:
        base = (self.config.base_url or "https://api.openai.com/v1").rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    async def complete_json(
        self, *, system_prompt: str, user_message: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        if httpx is None:
            raise LLMAdapterError("httpx is required for OpenAICompatibleAdapter", provider=self.config.provider, retryable=False)
        payload = {
            "model": self.config.model,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        }
        client = self._client or httpx.AsyncClient(timeout=self.config.timeout_s)
        owns_client = self._client is None
        try:
            resp = await client.post(self._endpoint(), headers=self._headers(), json=payload)
            if resp.status_code == 429:
                raise LLMAdapterError("Provider rate limited the request", provider=self.config.provider, retryable=True)
            if resp.status_code >= 400:
                raise LLMAdapterError(
                    f"Provider returned HTTP {resp.status_code}: {resp.text[:500]}",
                    provider=self.config.provider,
                    retryable=resp.status_code >= 500,
                )
            data = resp.json()
        except LLMAdapterError:
            raise
        except Exception as exc:  # noqa: BLE001 - network/protocol failure
            raise LLMAdapterError(f"Provider request failed: {exc}", provider=self.config.provider, retryable=True) from exc
        finally:
            if owns_client:
                await client.aclose()

        content = _extract_content(data)
        try:
            parsed = json.loads(content)
        except (TypeError, json.JSONDecodeError) as exc:
            raise LLMAdapterError(
                f"Model did not return a JSON object: {str(content)[:300]}",
                provider=self.config.provider,
                retryable=True,
            ) from exc
        if not isinstance(parsed, dict):
            raise LLMAdapterError("Model output must be a JSON object", provider=self.config.provider, retryable=True)
        return parsed


def _extract_content(data: dict[str, Any]) -> str:
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMAdapterError("Provider response has no choices[0].message", retryable=True) from exc
    content = message.get("content")
    if isinstance(content, str):
        return content
    # Some servers return content as a list of text parts.
    if isinstance(content, list):
        parts = [p.get("text", "") for p in content if isinstance(p, dict)]
        return "".join(parts)
    raise LLMAdapterError("Provider response message has no textual content", retryable=True)


class ReplayCorpus:
    """A persisted mapping of replay keys to structured model outputs."""

    def __init__(self, records: dict[str, Any] | None = None):
        self.records: dict[str, Any] = records or {}

    @classmethod
    def load(cls, path: str | Path) -> "ReplayCorpus":
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Replay corpus not found: {p}")
        return cls(json.loads(p.read_text(encoding="utf-8")))

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.records, indent=2, sort_keys=True), encoding="utf-8")

    def get(self, key: str) -> dict[str, Any] | None:
        value = self.records.get(key)
        return json.loads(json.dumps(value)) if isinstance(value, dict) else None

    def put(self, key: str, value: dict[str, Any]) -> None:
        self.records[key] = json.loads(json.dumps(value))


def _corpus_path(config: LLMConfig) -> Path:
    directory = Path(config.replay_dir) if config.replay_dir else DEFAULT_REPLAY_DIR
    return directory / f"{config.provider}_{_safe(config.model)}.json"


def _safe(text: str) -> str:
    return "".join(c if c.isalnum() or c in {"-", "_"} else "_" for c in text)


class ReplayAdapter:
    """Offline adapter that serves recorded model outputs.

    A missing recording raises :class:`LLMAdapterError` (retryable=False) so a
    stale or absent fixture is a visible failure, never a silent pass.
    """

    def __init__(self, config: LLMConfig | None = None, corpus: ReplayCorpus | None = None):
        self.config = config or LLMConfig(provider="replay", model="replay")
        if corpus is None:
            path = _corpus_path(self.config)
            # An absent corpus is not fatal at construction: the first real call
            # must fail loudly with "No replay recording", which is easier to
            # diagnose than a stack trace during adapter wiring.
            corpus = ReplayCorpus.load(path) if path.exists() else ReplayCorpus()
        self.corpus = corpus
        self.calls: list[str] = []

    async def complete_json(
        self, *, system_prompt: str, user_message: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        key = replay_key(system_prompt, request)
        self.calls.append(key)
        recorded = self.corpus.get(key)
        if recorded is None:
            raise LLMAdapterError(
                f"No replay recording for key {key}. Record it with LLMConfig.record_mode=true.",
                provider="replay",
                retryable=False,
            )
        return recorded


class RecordingAdapter:
    """Wrap another adapter and persist each transcript for offline replay."""

    def __init__(
        self,
        inner: LLMAdapter,
        corpus: ReplayCorpus | None = None,
        corpus_path: str | Path | None = None,
    ):
        self.inner = inner
        self.config = inner.config
        if corpus is None:
            path = corpus_path or _corpus_path(self.config)
            corpus = ReplayCorpus.load(path) if Path(path).exists() else ReplayCorpus()
        self.corpus = corpus
        self.path = Path(corpus_path) if corpus_path else _corpus_path(self.config)

    async def complete_json(
        self, *, system_prompt: str, user_message: str, request: dict[str, Any]
    ) -> dict[str, Any]:
        out = await self.inner.complete_json(
            system_prompt=system_prompt, user_message=user_message, request=request
        )
        self.corpus.put(replay_key(system_prompt, request), out)
        self.corpus.save(self.path)
        return out


def build_adapter(config: LLMConfig | None = None, *, corpus: ReplayCorpus | None = None) -> LLMAdapter:
    """Construct the adapter selected by configuration.

    ``provider == "mock"`` returns the deterministic mock, ``provider == "replay"``
    returns the replay adapter, anything else is treated as OpenAI-compatible.
    ``record_mode`` wraps the real adapter in a recorder.
    """
    config = config or LLMConfig.from_env()
    if config.provider == "mock":
        return MockLLMAdapter(config)
    if config.provider == "replay":
        return ReplayAdapter(config, corpus=corpus)
    adapter: LLMAdapter = OpenAICompatibleAdapter(config)
    if config.record_mode:
        return RecordingAdapter(adapter, corpus=corpus)
    return adapter


def make_model_call(adapter: LLMAdapter):
    """Adapt an :class:`LLMAdapter` to the wrapper's ``model_call`` signature."""

    async def _call(system_prompt: str, user_message: str, request: dict[str, Any]) -> dict[str, Any]:
        return await adapter.complete_json(
            system_prompt=system_prompt, user_message=user_message, request=request
        )

    return _call


__all__ = [
    "LLMConfig",
    "LLMAdapter",
    "LLMAdapterError",
    "MockLLMAdapter",
    "OpenAICompatibleAdapter",
    "ReplayCorpus",
    "ReplayAdapter",
    "RecordingAdapter",
    "build_adapter",
    "make_model_call",
    "replay_key",
    "prompt_hash",
    "request_hash",
]
