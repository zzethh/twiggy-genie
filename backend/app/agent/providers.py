"""Language-model providers. They only ever see the user's message and a short state summary."""
import asyncio
import json
import logging
from typing import Awaitable, Callable, Protocol

import httpx

log = logging.getLogger("twiggy.agent.llm")


class ProviderError(Exception):
    def __init__(self, kind: str, message: str = ""):
        super().__init__(message or kind)
        self.kind = kind  # timeout | rate_limit | unavailable | empty | invalid


class LLMProvider(Protocol):
    name: str

    async def complete(self, messages: list[dict]) -> str: ...


class OpenAICompatibleProvider:
    """Any /chat/completions endpoint (OpenAI, Groq, Gemini's OpenAI mode, OpenRouter, Ollama's /v1)."""

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = 20.0, name: str = "openai",
                 transport: httpx.AsyncBaseTransport | None = None):
        self.name, self.model = name, model
        self._http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport)
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    async def complete(self, messages: list[dict]) -> str:
        try:
            res = await self._http.post("/chat/completions", headers=self._headers, json={
                "model": self.model, "messages": messages, "temperature": 0,
                "response_format": {"type": "json_object"}})
        except httpx.TimeoutException:
            raise ProviderError("timeout") from None
        except httpx.HTTPError:
            raise ProviderError("unavailable") from None
        if res.status_code == 429:
            raise ProviderError("rate_limit")
        if res.status_code in (401, 403, 404) or res.status_code >= 500:
            log.warning("llm provider returned %s", res.status_code)  # never log headers or bodies
            raise ProviderError("unavailable")
        try:
            text = res.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("invalid") from None
        if not text or not text.strip():
            raise ProviderError("empty")
        return text


def OllamaProvider(base_url: str, model: str, timeout: float = 60.0) -> OpenAICompatibleProvider:
    """Ollama serves the OpenAI protocol under /v1; no key needed."""
    base = (base_url or "http://localhost:11434").rstrip("/")
    return OpenAICompatibleProvider(base if base.endswith("/v1") else base + "/v1", model, "", timeout, name="ollama")


Script = list[str | Exception] | Callable[[list[dict]], Awaitable[str] | str]


class MockProvider:
    """Deterministic test double: returns scripted replies (or raises scripted errors) and records what it was sent."""

    name = "mock"

    def __init__(self, script: Script):
        self.script, self.calls = script, []

    async def complete(self, messages: list[dict]) -> str:
        self.calls.append(messages)
        if callable(self.script):
            out = self.script(messages)
            return await out if asyncio.iscoroutine(out) else out
        if not self.script:
            raise ProviderError("unavailable", "mock script exhausted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def build_provider(settings) -> LLMProvider | None:
    kind = settings.llm_provider.strip().lower()
    if kind in ("", "rules", "none"):
        return None
    if kind == "ollama":
        return OllamaProvider(settings.llm_base_url, settings.llm_model, settings.llm_timeout_seconds)
    if kind in ("openai", "openai_compatible"):
        if not (settings.llm_base_url and settings.llm_model):
            raise ValueError("LLM_PROVIDER=openai needs LLM_BASE_URL and LLM_MODEL")
        return OpenAICompatibleProvider(settings.llm_base_url, settings.llm_model, settings.llm_api_key,
                                        settings.llm_timeout_seconds)
    raise ValueError(f"unknown LLM_PROVIDER {settings.llm_provider!r} (use rules, openai, openai_compatible or ollama)")


MAX_REPLY_CHARS = 8_000  # an interpretation is a few hundred characters; anything larger is not one


def parse_json_object(text: str) -> dict:
    if len(text) > MAX_REPLY_CHARS:
        raise ProviderError("invalid", "reply too long")
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):] if "{" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ProviderError("invalid", "no JSON object")
    try:
        value = json.loads(text[start:end + 1])
    except ValueError:
        raise ProviderError("invalid", "bad JSON") from None
    if not isinstance(value, dict):
        raise ProviderError("invalid", "not an object")
    return value
