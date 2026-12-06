"""
Integration tests for the natural language rule generator using a real LLM.

Skip automatically if no API key is configured.
Run with: python -m pytest tests/test_rule_generator_integration.py -v -s
"""
from __future__ import annotations

import os

import pytest

from src.pipeline.rule_generator import generate_rules_from_brief

# ---------------------------------------------------------------------------
# Skip marker — skip entire module if no API key is set
# ---------------------------------------------------------------------------
_HAS_KEY = bool(os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY"))
pytestmark = pytest.mark.skipif(not _HAS_KEY, reason="No LLM API key configured")

# ---------------------------------------------------------------------------
# Real analyst briefs for testing
# ---------------------------------------------------------------------------

_BRIEF_1 = (
    "重点是 1. 对 macro / IT spending / discretionary project 的点评，"
    "看市场环境对咨询有没有变好；2. 对 GenAI 点评；3. 对 DOGE 点评，"
    "埃森哲很多单子是政府。有提到关键词就立刻和我讲一下"
)

_BRIEF_2 = (
    "Focus on any commentary that steers to the 2024e exit growth rate "
    "(St +15% Q4) as an initial read for where 2025 guide will ultimately "
    "shake out (St +16%). Buyside expecting 2025 revenue growth close to 20%."
)

_BRIEF_3 = (
    "那几个核心点：US Mkt share, NFL, Parlays/Hold, Tax。提到就立刻发给我"
)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_brief_1_accenture_macro_genai_doge():
    rules = generate_rules_from_brief(
        _BRIEF_1,
        company_name="Accenture",
        ticker="ACN",
        stream_id="ACN_Q1_2025",
    )
    print(f"\n[Brief 1] Generated {len(rules)} rules:")
    for r in rules:
        print(f"  [{r.priority}] {r.rule_name}")
        print(f"    keywords: {r.keywords}")
        print(f"    topic: {r.topic_description}")
        print(f"    reference: {r.reference_context}")

    assert len(rules) >= 2, f"Expected at least 2 rules, got {len(rules)}"

    # All keywords must be in English (ASCII only — no CJK characters)
    for rule in rules:
        for kw in (rule.keywords or []):
            assert kw.isascii(), f"Keyword not in English: {kw!r}"

    # At least one rule should have red priority (due to "立刻")
    priorities = {r.priority for r in rules}
    assert "red" in priorities, "Expected at least one red-priority rule"

    # Rule IDs should be nl_rule_ prefixed
    assert all(r.rule_id.startswith("nl_rule_") for r in rules)


def test_brief_2_growth_rate_with_reference_context():
    rules = generate_rules_from_brief(
        _BRIEF_2,
        company_name="Accenture",
        ticker="ACN",
        stream_id="ACN_Q1_2025",
    )
    print(f"\n[Brief 2] Generated {len(rules)} rules:")
    for r in rules:
        print(f"  [{r.priority}] {r.rule_name}")
        print(f"    keywords: {r.keywords}")
        print(f"    reference: {r.reference_context}")

    assert len(rules) >= 1

    # All keywords must be ASCII
    for rule in rules:
        for kw in (rule.keywords or []):
            assert kw.isascii(), f"Keyword not in English: {kw!r}"

    # At least one rule should have reference_context with the numbers
    ref_texts = " ".join(r.reference_context or "" for r in rules)
    # The brief mentions +15%, +16%, 20% — at least some should be captured
    assert any(pct in ref_texts for pct in ["15", "16", "20"]), (
        f"Expected benchmark numbers in reference_context, got: {ref_texts!r}"
    )


def test_brief_3_sports_betting_core_topics():
    rules = generate_rules_from_brief(
        _BRIEF_3,
        company_name="DraftKings",
        ticker="DKNG",
        stream_id="DKNG_Q4_2024",
    )
    print(f"\n[Brief 3] Generated {len(rules)} rules:")
    for r in rules:
        print(f"  [{r.priority}] {r.rule_name}")
        print(f"    keywords: {r.keywords}")

    assert len(rules) >= 2

    # All keywords must be ASCII
    for rule in rules:
        for kw in (rule.keywords or []):
            assert kw.isascii(), f"Keyword not in English: {kw!r}"

    # "立刻" equivalent present → at least one red rule
    priorities = {r.priority for r in rules}
    assert "red" in priorities, "Expected red priority from '立刻'"

    # Keywords should include sports/betting terms
    all_keywords = " ".join(kw for r in rules for kw in (r.keywords or []))
    assert any(term in all_keywords.lower() for term in ["nfl", "parlay", "market share", "tax"]), (
        f"Expected sports/betting keywords, got: {all_keywords!r}"
    )
