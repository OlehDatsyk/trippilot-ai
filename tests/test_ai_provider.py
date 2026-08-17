"""Tests for structured JSON extraction from raw model output."""
from ai_provider import extract_json


def test_extract_json_plain():
    assert extract_json('{"a": 1, "b": "x"}') == {"a": 1, "b": "x"}


def test_extract_json_with_code_fence():
    text = '```json\n{"a": 1}\n```'
    assert extract_json(text) == {"a": 1}


def test_extract_json_with_surrounding_text():
    text = 'Sure, here is the result:\n{"a": 1, "b": [1,2,3]}\nLet me know if you need more.'
    assert extract_json(text) == {"a": 1, "b": [1, 2, 3]}


def test_extract_json_invalid_returns_none():
    assert extract_json("not json at all") is None


def test_extract_json_empty_returns_none():
    assert extract_json("") is None
