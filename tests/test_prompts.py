"""Prompt loading + tolerant JSON parsing tests."""

import pytest

from src.story_bank.prompts import load_prompt, parse_json_object


def test_load_redact_and_generate_prompts():
    redact = load_prompt("redact.v1")
    generate = load_prompt("generate.v1")
    assert redact.version == "redact@1.0"
    assert generate.version == "generate@1.0"
    assert "{source_text}" in redact.user_template
    assert "{redacted_text}" in generate.user_template


def test_parse_plain_json():
    assert parse_json_object('{"a": 1}') == {"a": 1}


def test_parse_json_with_code_fence():
    text = '```json\n{"a": 1, "b": [2, 3]}\n```'
    assert parse_json_object(text) == {"a": 1, "b": [2, 3]}


def test_parse_json_with_surrounding_prose():
    text = 'Here is the result:\n{"ok": true}\nThanks!'
    assert parse_json_object(text) == {"ok": True}


def test_parse_json_invalid_raises():
    with pytest.raises(ValueError):
        parse_json_object("not json at all")
