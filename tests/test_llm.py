from __future__ import annotations

import urllib.error

import pytest

from testing_workbench.config import ModelConfig
from testing_workbench.llm import (
    DeepSeekLLM,
    FakeLLM,
    LLMEmptyResponseError,
    LLMNetworkError,
)


def test_fake_llm_returns_text_without_network(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("real network should not be called")

    monkeypatch.setattr("urllib.request.urlopen", fail_if_called)
    llm = FakeLLM('{"ok": true}')

    result = llm.complete("return json")

    assert result.text == '{"ok": true}'
    assert result.provider == "fake"
    assert llm.calls[0]["prompt"] == "return json"


def test_fake_llm_rejects_empty_response():
    llm = FakeLLM(" ")

    with pytest.raises(LLMEmptyResponseError, match="empty response"):
        llm.complete("anything")


def test_deepseek_network_error_redacts_api_key(monkeypatch):
    secret = "sk-test-secret"
    config = ModelConfig(api_key=secret)
    llm = DeepSeekLLM(config)

    def fail_with_secret(*args, **kwargs):
        raise urllib.error.URLError(f"{secret} connection failed")

    monkeypatch.setattr("urllib.request.urlopen", fail_with_secret)

    with pytest.raises(LLMNetworkError) as raised:
        llm.complete("hello")

    assert secret not in str(raised.value)
    assert "<redacted>" in str(raised.value)
