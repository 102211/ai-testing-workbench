from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Iterable
from typing import Any, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError


T = TypeVar("T")
RepairCallback = Callable[[str, Exception], str]


class JSONParseError(ValueError):
    def __init__(self, message: str, *, raw_output: str = ""):
        super().__init__(message)
        self.raw_output = raw_output


def sanitize_raw_output(raw_text: str, secrets: Iterable[str] | None = None) -> str:
    sanitized = raw_text
    known_secrets = list(secrets or [])
    env_key = os.getenv("DEEPSEEK_API_KEY", "")
    if env_key:
        known_secrets.append(env_key)
    for secret in known_secrets:
        if secret:
            sanitized = sanitized.replace(secret, "<redacted>")
    return sanitized[:4000]


def _strip_markdown_fence(text: str) -> list[str]:
    blocks = re.findall(r"```(?:json|JSON)?\s*(.*?)```", text, flags=re.DOTALL)
    return [block.strip() for block in blocks if block.strip()]


def _extract_balanced_json(text: str) -> str:
    candidates = [*_strip_markdown_fence(text), text.strip()]
    for candidate in candidates:
        extracted = _find_first_json_value(candidate)
        if extracted:
            return extracted
    raise JSONParseError(
        "model response did not contain a JSON object or array",
        raw_output=sanitize_raw_output(text),
    )


def _find_first_json_value(text: str) -> str | None:
    opening_to_closing = {"{": "}", "[": "]"}
    for index, char in enumerate(text):
        if char not in opening_to_closing:
            continue
        closing = opening_to_closing[char]
        stack = [closing]
        in_string = False
        escaped = False
        for offset, current in enumerate(text[index + 1 :], start=index + 1):
            if escaped:
                escaped = False
                continue
            if current == "\\" and in_string:
                escaped = True
                continue
            if current == '"':
                in_string = not in_string
                continue
            if in_string:
                continue
            if current in opening_to_closing:
                stack.append(opening_to_closing[current])
                continue
            if stack and current == stack[-1]:
                stack.pop()
                if not stack:
                    return text[index : offset + 1]
        continue
    return None


def _validate(parsed: Any, schema_model: type[T] | Any) -> T:
    if isinstance(schema_model, type) and issubclass(schema_model, BaseModel):
        return schema_model.model_validate(parsed)
    return TypeAdapter(schema_model).validate_python(parsed)


def _load_and_validate(raw_text: str, schema_model: type[T] | Any) -> T:
    json_text = _extract_balanced_json(raw_text)
    parsed = json.loads(json_text)
    return _validate(parsed, schema_model)


def parse_model_json(
    raw_text: str,
    schema_model: type[T] | Any,
    repair_callback: RepairCallback | None = None,
    *,
    secrets: Iterable[str] | None = None,
) -> T:
    """Parse ordinary model text into a locally validated Pydantic object.

    A repair callback, when provided, is called at most once.
    """

    if not raw_text or not raw_text.strip():
        raise JSONParseError("model returned an empty response")

    try:
        return _load_and_validate(raw_text, schema_model)
    except (JSONParseError, json.JSONDecodeError, ValidationError) as first_error:
        if repair_callback is None:
            raise JSONParseError(
                f"failed to parse model JSON: {type(first_error).__name__}",
                raw_output=sanitize_raw_output(raw_text, secrets),
            ) from first_error

        repaired = repair_callback(raw_text, first_error)
        if not repaired or not repaired.strip():
            raise JSONParseError(
                "JSON repair returned an empty response",
                raw_output=sanitize_raw_output(raw_text, secrets),
            ) from first_error

        try:
            return _load_and_validate(repaired, schema_model)
        except (JSONParseError, json.JSONDecodeError, ValidationError) as repair_error:
            raise JSONParseError(
                f"failed to parse repaired model JSON: {type(repair_error).__name__}",
                raw_output=sanitize_raw_output(repaired, secrets),
            ) from repair_error
