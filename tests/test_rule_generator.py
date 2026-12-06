"""Unit tests for the natural language rule generator."""
from __future__ import annotations

import pytest

from src.pipeline.rule_generator import (
    _parse_rules_response,
    generate_rules_from_brief_mock,
)
from src.layer2.llm_analysis import build_user_prompt
from src.models.schemas import AlertRule, TranscriptChunk
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# Mock generator tests
# ---------------------------------------------------------------------------

def test_mock_generator_basic():
    rules = generate_rules_from_brief_mock("watch for macro and IT spending")
    assert len(rules) >= 1
    all_keywords = [kw for r in rules for kw in (r.keywords or [])]
    # Should capture at least one of the English words present
    assert any(kw in ("macro", "watch", "spending") for kw in all_keywords)


def test_mock_generator_multiple():
    brief = "1. macro environment 2. GenAI commentary 3. DOGE impact"
    rules = generate_rules_from_brief_mock(brief)
    assert len(rules) >= 2


def test_mock_generator_priority_red():
    rules = generate_rules_from_brief_mock("立刻告诉我 any mention of guidance cut")
    assert len(rules) >= 1
    assert rules[0].priority == "red"


def test_mock_generator_priority_info():
    rules = generate_rules_from_brief_mock("顺带看看 headcount changes if mentioned")
    assert len(rules) >= 1
    assert rules[0].priority == "info"


def test_mock_generator_stream_id():
    rules = generate_rules_from_brief_mock("watch for macro", stream_id="AAPL_Q1_2025")
    assert all(r.stream_id == "AAPL_Q1_2025" for r in rules)


def test_mock_generator_defaults_wildcard_stream():
    rules = generate_rules_from_brief_mock("watch for macro")
    assert all(r.stream_id == "*" for r in rules)


def test_mock_generator_rule_ids_are_nl_prefixed():
    rules = generate_rules_from_brief_mock("IT spending and GenAI")
    assert all(r.rule_id.startswith("nl_rule_") for r in rules)


# ---------------------------------------------------------------------------
# _parse_rules_response tests
# ---------------------------------------------------------------------------

_VALID_RESPONSE = [
    {
        "rule_name": "Macro Environment",
        "rule_type": "topic",
        "priority": "yellow",
        "keywords": ["macro", "macroeconomic", "economic conditions"],
        "topic_description": "Commentary on macroeconomic conditions",
        "reference_context": "Street expects +15% Q4 exit growth",
        "speaker_filter": ["CEO", "CFO"],
        "sentiment_threshold": None,
    },
    {
        "rule_name": "GenAI Adoption",
        "rule_type": "topic",
        "priority": "red",
        "keywords": ["GenAI", "generative AI", "AI adoption"],
        "topic_description": "Commentary on generative AI adoption and revenue contribution",
        "reference_context": None,
        "speaker_filter": None,
        "sentiment_threshold": None,
    },
]


def test_parse_rules_response_valid():
    rules = _parse_rules_response(_VALID_RESPONSE, stream_id="ACN_Q1_2025")
    assert len(rules) == 2
    assert rules[0].rule_name == "Macro Environment"
    assert rules[0].priority == "yellow"
    assert rules[0].reference_context == "Street expects +15% Q4 exit growth"
    assert rules[0].stream_id == "ACN_Q1_2025"
    assert rules[0].rule_id == "nl_rule_001"
    assert rules[1].rule_id == "nl_rule_002"
    assert rules[1].priority == "red"


def test_parse_rules_response_sets_enabled():
    rules = _parse_rules_response(_VALID_RESPONSE, stream_id="*")
    assert all(r.enabled for r in rules)


def test_parse_rules_response_malformed_skips_bad():
    mixed = [
        {"rule_name": "Good Rule", "priority": "yellow", "rule_type": "topic"},
        {},                                      # missing rule_name — should be skipped
        {"rule_name": "", "priority": "red"},    # empty rule_name — should be skipped
        {"rule_name": "Another Good Rule", "priority": "invalid_priority"},  # bad priority fixed to yellow
    ]
    rules = _parse_rules_response(mixed, stream_id="*")
    assert len(rules) == 2
    names = [r.rule_name for r in rules]
    assert "Good Rule" in names
    assert "Another Good Rule" in names
    # Bad priority should default to yellow
    another = next(r for r in rules if r.rule_name == "Another Good Rule")
    assert another.priority == "yellow"


def test_parse_rules_response_error_returns_empty():
    rules = _parse_rules_response({"error": "API key missing"}, stream_id="*")
    assert rules == []


def test_parse_rules_response_single_object():
    single = {
        "rule_name": "Single Rule",
        "rule_type": "topic",
        "priority": "info",
        "keywords": ["test"],
        "topic_description": "A test rule",
        "reference_context": None,
        "speaker_filter": None,
        "sentiment_threshold": None,
    }
    rules = _parse_rules_response(single, stream_id="*")
    assert len(rules) == 1
    assert rules[0].rule_name == "Single Rule"


# ---------------------------------------------------------------------------
# Reference context in Layer 2 prompt
# ---------------------------------------------------------------------------

def _make_chunk(text: str = "We saw strong IT demand this quarter.") -> TranscriptChunk:
    return TranscriptChunk(
        stream_id="ACN_Q1_2025",
        chunk_index=5,
        timestamp=datetime(2025, 3, 20, 14, 0, 0, tzinfo=timezone.utc),
        speaker_name="CEO",
        speaker_role="Chief Executive Officer",
        text=text,
    )


def test_reference_context_in_prompt():
    rules = [
        AlertRule(
            rule_id="nl_rule_001",
            rule_name="Growth Rate",
            stream_id="ACN_Q1_2025",
            priority="red",
            rule_type="topic",
            keywords=["growth", "revenue"],
            topic_description="Watch for growth rate commentary",
            reference_context="Street estimate: Q4 exit growth rate +15%; buyside expecting ~20% for 2025",
            enabled=True,
        ),
        AlertRule(
            rule_id="nl_rule_002",
            rule_name="GenAI",
            stream_id="ACN_Q1_2025",
            priority="yellow",
            rule_type="topic",
            keywords=["GenAI", "AI"],
            topic_description="Watch for GenAI adoption commentary",
            reference_context=None,
            enabled=True,
        ),
    ]
    chunk = _make_chunk()
    prompt = build_user_prompt(chunk, [], [], rules, ["keyword match: growth"])

    assert "Reference Context" in prompt
    assert "Street estimate" in prompt
    assert "Growth Rate" in prompt
    # Rule without reference_context should not appear in reference section
    assert prompt.count("Reference Context") == 1
