from __future__ import annotations

from types import SimpleNamespace

import httpx
import openai
import pytest

from testing_workbench.config import LLMConfig, ModelConfig
from testing_workbench.llm import (
    DeepSeekLLM,
    FakeLLM,
    LLMEmptyResponseError,
    LLMNetworkError,
    LLMTimeoutError,
)


def test_fake_llm_returns_text_without_network(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("real network should not be called")

    monkeypatch.setattr("testing_workbench.llm.OpenAI", fail_if_called)
    llm = FakeLLM('{"ok": true}')

    result = llm.complete("return json")

    assert result.text == '{"ok": true}'
    assert result.provider == "fake"
    assert llm.calls[0]["prompt"] == "return json"


def test_fake_llm_rejects_empty_response():
    llm = FakeLLM(" ")

    with pytest.raises(LLMEmptyResponseError, match="empty response"):
        llm.complete("anything")


def test_deepseek_client_receives_bounded_timeout_and_retries(monkeypatch):
    captured: dict = {}
    request_options: dict = {}

    class Completions:
        def create(self, **kwargs):
            request_options.update(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"ok": true}'),
                        finish_reason="stop",
                    )
                ],
                model="deepseek-chat",
                usage=SimpleNamespace(model_dump=lambda: {"total_tokens": 10}),
            )

    class Client:
        chat = SimpleNamespace(completions=Completions())

    def make_client(**kwargs):
        captured.update(kwargs)
        return Client()

    monkeypatch.setattr("testing_workbench.llm.OpenAI", make_client)
    llm = DeepSeekLLM(
        ModelConfig(api_key="sk-test"),
        LLMConfig(timeout_seconds=180, max_retries=2),
    )

    result = llm.complete("return JSON", temperature=0.1)

    assert result.text == '{"ok": true}'
    assert captured["timeout"] == 180
    assert captured["max_retries"] == 2
    assert captured["base_url"] == "https://api.deepseek.com"
    assert "response_format" not in request_options


def test_deepseek_timeout_is_wrapped_without_outer_retry():
    calls = 0

    class Completions:
        def create(self, **kwargs):
            nonlocal calls
            calls += 1
            raise openai.APITimeoutError(httpx.Request("POST", "https://example.test"))

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    llm = DeepSeekLLM(
        ModelConfig(api_key="sk-test"),
        LLMConfig(timeout_seconds=180, max_retries=2),
        client=client,
    )

    with pytest.raises(LLMTimeoutError, match="180 seconds"):
        llm.complete("hello")

    assert calls == 1


def test_deepseek_network_error_redacts_api_key():
    secret = "sk-test-secret"

    class Completions:
        def create(self, **kwargs):
            raise openai.APIConnectionError(
                message=f"{secret} connection failed",
                request=httpx.Request("POST", "https://example.test"),
            )

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    llm = DeepSeekLLM(ModelConfig(api_key=secret), client=client)

    with pytest.raises(LLMNetworkError) as raised:
        llm.complete("hello")

    assert secret not in str(raised.value)
    assert "<redacted>" in str(raised.value)
