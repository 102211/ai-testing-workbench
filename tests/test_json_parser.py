from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict

from testing_workbench.json_parser import JSONParseError, parse_model_json


class ParsedExample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    count: int = 0


def test_plain_json_can_be_parsed():
    result = parse_model_json('{"name": "plain", "count": 1}', ParsedExample)

    assert result.name == "plain"
    assert result.count == 1


def test_json_markdown_code_block_can_be_parsed():
    result = parse_model_json(
        """```json
{"name": "fenced", "count": 2}
```""",
        ParsedExample,
    )

    assert result.name == "fenced"
    assert result.count == 2


def test_json_can_be_extracted_from_surrounding_text():
    result = parse_model_json(
        'Here is the result:\n{"name": "surrounded", "count": 3}\nDone.',
        ParsedExample,
    )

    assert result.name == "surrounded"
    assert result.count == 3


def test_invalid_json_triggers_one_repair_and_validates():
    calls = []

    def repair(raw_text: str, error: Exception) -> str:
        calls.append((raw_text, type(error).__name__))
        return '{"name": "repaired", "count": 4}'

    result = parse_model_json('{"name": "broken",}', ParsedExample, repair)

    assert result.name == "repaired"
    assert calls == [('{"name": "broken",}', "JSONDecodeError")]


def test_repair_failure_raises_clear_error():
    calls = 0

    def repair(raw_text: str, error: Exception) -> str:
        nonlocal calls
        calls += 1
        return '{"name": 123}'

    with pytest.raises(JSONParseError, match="failed to parse repaired model JSON"):
        parse_model_json('{"name": "broken",}', ParsedExample, repair)

    assert calls == 1


def test_empty_response_is_rejected():
    with pytest.raises(JSONParseError, match="empty response"):
        parse_model_json("   ", ParsedExample)


def test_api_key_is_redacted_from_json_parse_error(monkeypatch):
    secret = "sk-test-secret"
    monkeypatch.setenv("DEEPSEEK_API_KEY", secret)

    with pytest.raises(JSONParseError) as raised:
        parse_model_json(f"not json {secret}", ParsedExample)

    assert secret not in str(raised.value)
    assert secret not in raised.value.raw_output
    assert "<redacted>" in raised.value.raw_output
