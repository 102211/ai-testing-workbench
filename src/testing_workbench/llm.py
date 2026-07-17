from __future__ import annotations

from typing import Any, Protocol

import openai
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from testing_workbench.config import LLMConfig, ModelConfig
from testing_workbench.schemas import SourceReference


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
        max_tokens: int | None = None,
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

    def __init__(
        self,
        config: ModelConfig,
        runtime: LLMConfig | None = None,
        *,
        client: Any | None = None,
    ):
        runtime = runtime or LLMConfig()
        self._api_key = _secret_value(config.api_key)
        self.base_url = config.base_url.rstrip("/")
        self.model = config.model
        self.timeout_seconds = runtime.timeout_seconds
        self.max_retries = runtime.max_retries
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = OpenAI(
                api_key=self._api_key,
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                max_retries=self.max_retries,
            )
        return self._client

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMCallResult:
        if not self._api_key:
            raise LLMConfigurationError("DEEPSEEK_API_KEY is required")
        if not prompt.strip():
            raise LLMEmptyResponseError("prompt must not be blank")

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        request_options: dict[str, Any] = {"model": self.model, "messages": messages}
        if temperature is not None:
            request_options["temperature"] = temperature
        if max_tokens is not None:
            request_options["max_tokens"] = max_tokens

        try:
            client = self._get_client()
            if timeout_seconds is not None:
                client = client.with_options(timeout=timeout_seconds)
            completion = client.chat.completions.create(**request_options)
        except openai.APITimeoutError as exc:
            raise LLMTimeoutError(
                f"LLM request timed out after {timeout_seconds or self.timeout_seconds:g} seconds"
            ) from exc
        except openai.APIStatusError as exc:
            raise LLMNetworkError(f"LLM provider returned HTTP {exc.status_code}") from exc
        except openai.APIConnectionError as exc:
            message = _sanitize_error_message(str(exc), self._api_key)
            raise LLMNetworkError(f"LLM network error: {message}") from exc
        except openai.OpenAIError as exc:
            message = _sanitize_error_message(str(exc), self._api_key)
            raise LLMNetworkError(f"LLM client error: {message}") from exc

        try:
            choice = completion.choices[0]
            text = choice.message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMEmptyResponseError("LLM response did not contain text content") from exc

        if not isinstance(text, str) or not text.strip():
            raise LLMEmptyResponseError("LLM returned an empty response")

        usage = getattr(completion, "usage", None)
        if usage is None:
            usage_data: dict[str, Any] = {}
        elif hasattr(usage, "model_dump"):
            usage_data = usage.model_dump()
        elif isinstance(usage, dict):
            usage_data = usage
        else:
            usage_data = {}

        return LLMCallResult(
            text=text,
            provider="deepseek",
            model=str(getattr(completion, "model", None) or self.model),
            usage=usage_data,
            finish_reason=getattr(choice, "finish_reason", None),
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
        max_tokens: int | None = None,
    ) -> LLMCallResult:
        self.calls.append(
            {
                "prompt": prompt,
                "system_prompt": system_prompt,
                "temperature": temperature,
                "timeout_seconds": timeout_seconds,
                "max_tokens": max_tokens,
            }
        )
        if not self._responses:
            raise LLMEmptyResponseError("FakeLLM has no remaining responses")
        text = self._responses.pop(0)
        if not text.strip():
            raise LLMEmptyResponseError("FakeLLM returned an empty response")
        return LLMCallResult(text=text, provider="fake", model="fake-model")
