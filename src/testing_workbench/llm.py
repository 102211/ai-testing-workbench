from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from testing_workbench.config import ModelConfig


class LLMError(RuntimeError):
    """Base class for safe LLM errors."""


class LLMConfigurationError(LLMError):
    """Raised when the LLM client is missing required configuration."""


class LLMNetworkError(LLMError):
    """Raised when the LLM provider cannot be reached."""


class LLMTimeoutError(LLMNetworkError):
    """Raised when the LLM provider times out."""


class LLMEmptyResponseError(LLMError):
    """Raised when the LLM provider returns no usable text."""


class SourceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str | None = None
    path: str | None = None
    title: str | None = None


class LLMCallResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    provider: str = "deepseek"
    model: str
    usage: dict[str, Any] = Field(default_factory=dict)
    finish_reason: str | None = None


class TextLLM(Protocol):
    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMCallResult:
        """Return plain model text without provider-specific structured output."""


def _secret_value(secret: SecretStr | str) -> str:
    return secret.get_secret_value() if isinstance(secret, SecretStr) else secret


def _sanitize_error_message(message: str, api_key: str) -> str:
    if api_key:
        message = message.replace(api_key, "<redacted>")
    return message[:300]


class DeepSeekLLM:
    """Small OpenAI-compatible DeepSeek text client.

    It intentionally sends ordinary chat-completion requests only. It does not
    use response_format, with_structured_output, or any provider-enforced JSON.
    """

    def __init__(self, config: ModelConfig):
        self._api_key = _secret_value(config.api_key)
        self.base_url = config.base_url.rstrip("/")
        self.model = config.model
        self.timeout_seconds = config.timeout_seconds

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMCallResult:
        if not self._api_key:
            raise LLMConfigurationError("DEEPSEEK_API_KEY is required")
        if not prompt.strip():
            raise LLMEmptyResponseError("prompt must not be blank")

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
        }
        if temperature is not None:
            payload["temperature"] = temperature

        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        timeout = timeout_seconds or self.timeout_seconds

        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                response_body = response.read().decode("utf-8")
        except TimeoutError as exc:
            raise LLMTimeoutError("LLM request timed out") from exc
        except socket.timeout as exc:
            raise LLMTimeoutError("LLM request timed out") from exc
        except urllib.error.HTTPError as exc:
            raise LLMNetworkError(f"LLM provider returned HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            reason = _sanitize_error_message(str(exc.reason), self._api_key)
            if "timed out" in reason.lower():
                raise LLMTimeoutError("LLM request timed out") from exc
            raise LLMNetworkError(f"LLM network error: {reason}") from exc
        except OSError as exc:
            message = _sanitize_error_message(str(exc), self._api_key)
            raise LLMNetworkError(f"LLM network error: {message}") from exc

        try:
            parsed = json.loads(response_body)
            choice = parsed["choices"][0]
            text = choice["message"]["content"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise LLMEmptyResponseError("LLM response did not contain text content") from exc

        if not isinstance(text, str) or not text.strip():
            raise LLMEmptyResponseError("LLM returned an empty response")

        return LLMCallResult(
            text=text,
            provider="deepseek",
            model=str(parsed.get("model") or self.model),
            usage=parsed.get("usage") or {},
            finish_reason=choice.get("finish_reason"),
        )


class FakeLLM:
    """Deterministic test double for workflow nodes and parser tests."""

    def __init__(self, responses: list[str] | tuple[str, ...] | str):
        if isinstance(responses, str):
            responses = [responses]
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
    ) -> LLMCallResult:
        self.calls.append(
            {
                "prompt": prompt,
                "system_prompt": system_prompt,
                "temperature": temperature,
                "timeout_seconds": timeout_seconds,
            }
        )
        if not self._responses:
            raise LLMEmptyResponseError("FakeLLM has no remaining responses")
        text = self._responses.pop(0)
        if not text.strip():
            raise LLMEmptyResponseError("FakeLLM returned an empty response")
        return LLMCallResult(text=text, provider="fake", model="fake-model")
