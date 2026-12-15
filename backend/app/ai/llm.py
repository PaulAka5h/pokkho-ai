"""Structured-output LLM providers for app/ (DOCS/providers.md governs which may run).

There is no mock provider: a model answers or the call fails with AllProvidersFailed
(nothing fake is ever saved). Tests inject a fake LLM through app.state.llm_override.

- ollama: local OpenAI-compatible server. LLM_BASE_URL must be localhost so no
  data leaves the machine. Output is requested with a JSON schema
  (response_format json_schema) and validated by the caller with Pydantic.
- gemini: Google Gemini API, free tier, approved for SYNTHETIC SAMPLE DATA ONLY;
  refused in production. JSON schema output, temperature 0. The key is sent in
  a header, never in the URL.

- groq, openrouter: free-tier OpenAI-compatible APIs, approved for
  SYNTHETIC/PUBLIC DATA ONLY and refused in production (same rule as Gemini).
  JSON mode (response_format json_object) plus the JSON schema in the system
  prompt; the caller validates with Pydantic.

Fallback chain (resolve_chain): LLM_FALLBACK_CHAIN, e.g.
"groq,openrouter,gemini,gemini_fallback". A provider without a key or model, or not
in LLM_APPROVED_PROVIDERS, is skipped; with no usable provider the call raises
LLMNotConfigured. "mock" is rejected at startup (Settings).

Prompts and responses are never logged.
"""

import json
import logging
from dataclasses import dataclass, field, is_dataclass, replace
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from app.ai.usage import metered_call, report_usage
from app.config import Settings

logger = logging.getLogger("pokkhoai")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class BadCompletion(ValueError):
    """A completion that cannot be used: `reason` is the content-free code that is logged."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class LLMNotConfigured(RuntimeError):
    """The requested provider cannot run here; endpoints answer NOT_CONFIGURED."""


class StructuredLLM(Protocol):
    provider: str
    model: str

    def complete_json(self, system: str, user: str, schema_name: str, schema: dict[str, Any]) -> str: ...


@dataclass
class OpenAICompatibleLLM:
    """Chat-completions API (Ollama, Groq, OpenRouter).

    json_mode "json_schema" sends the schema as response_format (local Ollama);
    "json_object" asks for a JSON object and puts the schema in the system prompt,
    which every hosted free-tier model accepts.
    """

    base_url: str
    model: str
    timeout: float
    transport: httpx.BaseTransport | None = None
    provider: str = "ollama"
    api_key: str | None = field(default=None, repr=False)
    json_mode: str = "json_schema"
    max_tokens: int | None = None  # per feature (app.ai.usage.MAX_OUTPUT_TOKENS)
    reasoning_effort: str | None = None  # low|medium|high; reasoning models (gpt-oss) count reasoning in max_tokens

    def complete_json(self, system: str, user: str, schema_name: str, schema: dict[str, Any]) -> str:
        if self.json_mode == "json_schema":
            response_format: dict[str, Any] = {
                "type": "json_schema", "json_schema": {"name": schema_name, "schema": schema, "strict": True}}
        else:
            response_format = {"type": "json_object"}
            system = (f"{system}\n\nAnswer with one JSON object only (no prose, no code fence) that is valid "
                      f"against this JSON Schema named {schema_name}:\n{json.dumps(schema, separators=(',', ':'))}")
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": response_format,
        }
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
            response = client.post(f"{self.base_url.rstrip('/')}/chat/completions", json=body, headers=headers)
            response.raise_for_status()
            payload = response.json()
        usage = payload.get("usage") if isinstance(payload, dict) else None
        if isinstance(usage, dict):  # cached prefix tokens: OpenAI-style prompt caching (Groq, OpenRouter)
            details = usage.get("prompt_tokens_details") or {}
            report_usage(usage.get("prompt_tokens"), usage.get("completion_tokens"),
                         details.get("cached_tokens") if isinstance(details, dict) else None)
        try:
            choice = payload["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError("unexpected completion shape") from error
        finish = choice.get("finish_reason")
        text_length = len(content) if isinstance(content, str) else 0
        logger.info("llm.response", extra={
            "event": "llm.response", "provider": self.provider, "model": self.model, "finish_reason": finish,
            "max_tokens": self.max_tokens, "response_chars": text_length,
            "input_tokens": (usage or {}).get("prompt_tokens") if isinstance(usage, dict) else None,
            "output_tokens": (usage or {}).get("completion_tokens") if isinstance(usage, dict) else None,
            "reasoning_tokens": _reasoning_tokens(usage), "reasoning_effort": self.reasoning_effort})
        if finish == "length":  # cut off at max_tokens (often by reasoning): never a usable answer
            raise BadCompletion("truncated")
        if not isinstance(content, str) or not content.strip():
            raise BadCompletion("empty_response")
        return _strip_fence(content)


OllamaLLM = OpenAICompatibleLLM  # backwards-compatible name


def _reasoning_tokens(usage: Any) -> int | None:
    details = usage.get("completion_tokens_details") if isinstance(usage, dict) else None
    return details.get("reasoning_tokens") if isinstance(details, dict) else None


def _strip_fence(text: str) -> str:
    """Some free models wrap JSON in a ```json fence even in JSON mode."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        stripped = stripped.rsplit("```", 1)[0]
    return stripped.strip()


GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _gemini_schema(node: Any) -> Any:
    """Copy of the schema for Gemini without keywords its decoder rejects or cannot compile.

    Length, item-count, pattern, format, and numeric bounds make Gemini answer 400
    "too many states". Pydantic still enforces every one of them on the response.
    """
    unsupported = {"additionalProperties", "title", "default", "maxLength", "minLength", "maxItems",
                   "minItems", "pattern", "format", "minimum", "maximum", "exclusiveMinimum",
                   "exclusiveMaximum"}
    if isinstance(node, dict):
        return {k: _gemini_schema(v) for k, v in node.items() if k not in unsupported}
    if isinstance(node, list):
        return [_gemini_schema(v) for v in node]
    return node


@dataclass
class GeminiLLM:
    api_key: str = field(repr=False)
    model: str
    timeout: float
    transport: httpx.BaseTransport | None = None
    provider: str = "gemini"
    fallback_model: str | None = None  # GEMINI_FALLBACK_MODEL: tried when `model` gives up (app.ai.structured)
    max_tokens: int | None = None  # per feature (app.ai.usage.MAX_OUTPUT_TOKENS)

    def complete_json(self, system: str, user: str, schema_name: str, schema: dict[str, Any]) -> str:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseJsonSchema": _gemini_schema(schema),
                **({"maxOutputTokens": self.max_tokens} if self.max_tokens else {}),
            },
        }
        with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
            response = client.post(
                GEMINI_ENDPOINT.format(model=self.model), json=body,
                headers={"x-goog-api-key": self.api_key},
            )
            response.raise_for_status()
            payload = response.json()
        meta = payload.get("usageMetadata") if isinstance(payload, dict) else None
        if isinstance(meta, dict):  # Gemini implicit prompt caching reports cachedContentTokenCount
            report_usage(meta.get("promptTokenCount"), meta.get("candidatesTokenCount"),
                         meta.get("cachedContentTokenCount"))
        try:
            return "".join(p.get("text", "") for p in payload["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError("unexpected Gemini response shape") from error


def approved_providers(settings: Settings) -> set[str]:
    return {p.strip().lower() for p in settings.llm_approved_providers.split(",") if p.strip()}


def strict_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Pydantic schema with $defs inlined; strict providers reject $ref in some versions."""
    defs = schema.get("$defs", {})

    def inline(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return inline(defs[node["$ref"].split("/")[-1]])
            return {k: inline(v) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [inline(v) for v in node]
        return node

    return json.loads(json.dumps(inline(schema)))


# ------------------------------------------------------------------ provider chain
CHAIN_PROVIDERS = ("gemini", "gemini_fallback", "groq", "openrouter", "ollama")
HOSTED_FREE_TIER = {"groq", "openrouter"}


class AllProvidersFailed(RuntimeError):
    """Every provider in the chain failed (rate limit, outage, timeout, invalid output).

    `failures` are "provider:reason" strings (never prompts or outputs). `retryable` is True when each
    failure is transient (HTTP 429/408/5xx, timeout, transport), so a long job may pause and resume.
    """

    def __init__(self, failures: list[str]):
        super().__init__("All AI providers failed: " + (", ".join(failures) or "none configured"))
        self.failures = failures

    @property
    def retryable(self) -> bool:
        transient = ("http_429", "http_408", "http_5", "timeout", "transport_", "deadline")
        return bool(self.failures) and all(f.split(":", 1)[-1].startswith(transient) for f in self.failures)


def failure_reason(error: Exception) -> str:
    """Short, content-free reason for a provider error."""
    if isinstance(error, httpx.TimeoutException):
        return "timeout"
    if isinstance(error, BadCompletion):
        return error.reason
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status is not None:
        return f"http_{status}"
    if isinstance(error, httpx.HTTPError):
        return f"transport_{type(error).__name__}"
    return "invalid_response"


@dataclass
class LLMChain:
    """Providers in order; app.ai.structured tries each in turn and raises AllProvidersFailed."""

    providers: list[StructuredLLM]
    skipped: list[str] = field(default_factory=list)  # "name:reason", for logs and warnings

    @property
    def provider(self) -> str:
        return self.providers[0].provider

    @property
    def model(self) -> str:
        return self.providers[0].model

    @property
    def signature(self) -> str:
        """provider/model of every entry, in order: part of result-cache keys."""
        return ",".join(f"{p.provider}/{p.model}" for p in self.providers)

    def with_timeout(self, seconds: float) -> "LLMChain":
        """The same chain with every provider's HTTP timeout set (short calls: query rewriting)."""
        bounded = [replace(p, timeout=seconds) if is_dataclass(p) and hasattr(p, "timeout") else p
                   for p in self.providers]
        return LLMChain(bounded, self.skipped)

    def complete_json(self, system: str, user: str, schema_name: str, schema: dict[str, Any]) -> str:
        """First provider that answers; AllProvidersFailed when none does."""
        failures: list[str] = []
        for llm in self.providers:
            try:
                return metered_call(llm, system, user, schema_name, schema)
            except (httpx.HTTPError, ValueError) as error:
                reason = failure_reason(error)
                failures.append(f"{llm.provider}:{reason}")
                logger.warning("llm.provider_failed", extra={"event": "llm.provider_failed", "provider": llm.provider,
                                                              "model": llm.model, "reason": reason})
        raise AllProvidersFailed(failures)


def chain_names(settings: Settings) -> list[str]:
    if settings.llm_fallback_chain:
        names = [n.strip().lower() for n in settings.llm_fallback_chain.split(",") if n.strip()]
    elif settings.llm_provider:
        names = [settings.llm_provider] + (["gemini_fallback"] if settings.llm_provider == "gemini" else [])
    else:
        raise LLMNotConfigured("LLM_FALLBACK_CHAIN is not set")
    unknown = [n for n in names if n not in CHAIN_PROVIDERS]
    if unknown:
        raise LLMNotConfigured(f"Unknown provider(s) in LLM_FALLBACK_CHAIN: {', '.join(unknown)}")
    return names


def _secret(value) -> str | None:
    return value.get_secret_value() if value is not None and value.get_secret_value().strip() else None


def _build(name: str, settings: Settings, transport: httpx.BaseTransport | None) -> StructuredLLM:
    """One chain entry, or LLMNotConfigured with the reason it cannot run here."""
    approval = "gemini" if name == "gemini_fallback" else name
    if approval not in approved_providers(settings):
        raise LLMNotConfigured("not_approved")
    timeout = settings.llm_timeout_seconds
    if name in ("gemini", "gemini_fallback") or name in HOSTED_FREE_TIER:
        if settings.app_env == "production":
            raise LLMNotConfigured("synthetic_data_only")  # free tiers: never production (DOCS/providers.md)
    if name in ("gemini", "gemini_fallback"):
        key = _secret(settings.gemini_api_key)
        model = settings.gemini_model if name == "gemini" else settings.gemini_fallback_model
        if not key or not model:
            raise LLMNotConfigured("no_key_or_model")
        return GeminiLLM(key, model, timeout, transport)
    if name in HOSTED_FREE_TIER:
        key = _secret(getattr(settings, f"{name}_api_key"))
        model = getattr(settings, f"{name}_model")
        if not key or not model:
            raise LLMNotConfigured("no_key_or_model")
        effort = settings.groq_reasoning_effort if name == "groq" and model.startswith("openai/gpt-oss") else None
        return OpenAICompatibleLLM(getattr(settings, f"{name}_base_url"), model, timeout, transport,
                                   provider=name, api_key=key, json_mode="json_object", reasoning_effort=effort)
    if name == "ollama":
        if not settings.llm_base_url or not settings.llm_model:
            raise LLMNotConfigured("no_key_or_model")
        if urlparse(settings.llm_base_url).hostname not in LOCAL_HOSTS:
            raise LLMNotConfigured("not_localhost")
        return OpenAICompatibleLLM(settings.llm_base_url, settings.llm_model, timeout, transport)
    raise LLMNotConfigured("unknown")


def resolve_chain(settings: Settings, transport: httpx.BaseTransport | None = None) -> LLMChain:
    """The usable providers in chain order, or LLMNotConfigured when none can run here."""
    providers: list[StructuredLLM] = []
    skipped: list[str] = []
    for name in chain_names(settings):
        try:
            providers.append(_build(name, settings, transport))
        except LLMNotConfigured as reason:
            skipped.append(f"{name}:{reason}")
    if providers:
        return LLMChain(providers, skipped)
    raise LLMNotConfigured("No LLM provider in the chain can run here: " + ", ".join(skipped))


def resolve_llm(app) -> LLMChain:
    """The chain for a request or job. `app.state.llm_override` is set by test fixtures only."""
    override = getattr(app.state, "llm_override", None)
    if override is not None:
        return override
    return resolve_chain(app.state.settings, getattr(app.state, "llm_transport", None))
