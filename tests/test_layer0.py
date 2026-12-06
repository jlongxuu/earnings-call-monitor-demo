from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.layer0.structural import (
    detect_formulaic_phrases,
    detect_numeric_patterns,
    detect_session_transition,
    detect_speaker_change,
    run_layer0,
)
from src.models.schemas import AlertRule, TranscriptChunk

_TS = datetime(2025, 1, 30, 21, 0, 0, tzinfo=timezone.utc)
_STREAM = "AAPL_Q1_2025"


def _chunk(text: str, speaker: str = "Tim Cook", role: str = "CEO", index: int = 0) -> TranscriptChunk:
    return TranscriptChunk(
        stream_id=_STREAM,
        chunk_index=index,
        timestamp=_TS,
        speaker_name=speaker,
        speaker_role=role,
        text=text,
    )


def _speaker_rule(speaker_filter: list[str] | None = None) -> AlertRule:
    return AlertRule(
        rule_id="r_sc",
        rule_name="CFO begins speaking",
        stream_id=_STREAM,
        priority="yellow",
        rule_type="speaker_change",
        speaker_filter=speaker_filter,
    )


# ---------------------------------------------------------------------------
# 1. Speaker change — rule matches
# ---------------------------------------------------------------------------
def test_speaker_change_detection():
    prev = _chunk("Some previous text.", speaker="Tim Cook", role="CEO", index=0)
    curr = _chunk("Let me walk you through the financials.", speaker="Kevan Parekh", role="CFO", index=1)
    rules = [_speaker_rule(speaker_filter=["CFO"])]

    alerts = detect_speaker_change(curr, prev, rules)
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.priority == "yellow"
    assert "Kevan Parekh" in alert.headline
    assert alert.metadata["detector"] == "speaker_change"
    assert alert.metadata["previous_speaker"] == "Tim Cook"
    assert alert.metadata["current_speaker"] == "Kevan Parekh"


# ---------------------------------------------------------------------------
# 2. Speaker change — rule's speaker_filter doesn't match
# ---------------------------------------------------------------------------
def test_speaker_change_no_rule_match():
    prev = _chunk("Previous text.", speaker="Tim Cook", role="CEO", index=0)
    curr = _chunk("Operator speaking.", speaker="Operator", role="Operator", index=1)
    rules = [_speaker_rule(speaker_filter=["CFO"])]  # filter is CFO, but new speaker is Operator

    alerts = detect_speaker_change(curr, prev, rules)
    assert alerts == []


# ---------------------------------------------------------------------------
# 3. Numeric detection — dollar and percentage in text
# ---------------------------------------------------------------------------
def test_numeric_detection():
    chunk = _chunk("Total revenue was $124.3 billion and gross margin was 46.9%.")
    alerts = detect_numeric_patterns(chunk, rules=[])

    assert len(alerts) == 1
    numbers = alerts[0].metadata["matched_numbers"]
    # Should capture the dollar amount and the percentage
    combined = " ".join(numbers)
    assert "$124.3 billion" in combined or any("124" in n for n in numbers)
    assert any("46.9" in n for n in numbers)


# ---------------------------------------------------------------------------
# 4. Numeric detection — no numbers in chunk
# ---------------------------------------------------------------------------
def test_numeric_no_numbers():
    chunk = _chunk("We are very excited about the upcoming product launches.")
    alerts = detect_numeric_patterns(chunk, rules=[])
    assert alerts == []


# ---------------------------------------------------------------------------
# 5. Session transition — Q&A start phrase
# ---------------------------------------------------------------------------
def test_qa_transition():
    chunk = _chunk(
        "Thank you, Kevan. We ask that you please limit yourself to one question. "
        "Operator, can you please open the line for questions?",
        speaker="Suhasini Chandramouli",
        role="Investor Relations",
    )
    alerts = detect_session_transition(chunk, previous_chunk=None, rules=[])
    assert len(alerts) >= 1
    types = [a.metadata["transition_type"] for a in alerts]
    assert "qa_start" in types


# ---------------------------------------------------------------------------
# 6. Formulaic — high significance phrase → yellow
# ---------------------------------------------------------------------------
def test_formulaic_high_significance():
    chunk = _chunk("We are raising guidance for the second quarter.")
    # "raised guidance" won't match "raising guidance" — use exact phrase
    chunk2 = _chunk("Management has raised guidance for Q2.")
    alerts = detect_formulaic_phrases(chunk2, rules=[])
    yellow = [a for a in alerts if a.priority == "yellow"]
    assert len(yellow) >= 1
    assert any("raised guidance" in a.headline for a in yellow)


# ---------------------------------------------------------------------------
# 7. Keyword rule match
# ---------------------------------------------------------------------------
def test_keyword_rule_match():
    rule = AlertRule(
        rule_id="r_kw",
        rule_name="iPhone demand alert",
        stream_id=_STREAM,
        priority="red",
        rule_type="keyword",
        keywords=["iPhone", "demand"],
    )
    chunk = _chunk("iPhone demand was strong across all regions this quarter.")
    alerts = detect_formulaic_phrases(chunk, rules=[rule])

    rule_alerts = [a for a in alerts if a.trigger_rule_id == "r_kw"]
    assert len(rule_alerts) >= 1
    matched = rule_alerts[0].metadata["matched_keywords"]
    assert "iPhone" in matched or "demand" in matched


# ---------------------------------------------------------------------------
# 8. run_layer0 integration — multiple detectors, dedup, sort
# ---------------------------------------------------------------------------
def test_run_layer0_integration():
    prev = _chunk("Opening remarks.", speaker="Tim Cook", role="CEO", index=0)
    # CFO takes over with numbers and guidance language
    curr = _chunk(
        "Gross margin was 46.9 percent. Looking ahead, we expect continued expansion.",
        speaker="Kevan Parekh",
        role="CFO",
        index=1,
    )
    rules = [_speaker_rule(speaker_filter=["CFO"])]

    alerts = run_layer0(curr, prev, rules)
    assert len(alerts) > 0

    # Sorted: red < yellow < info
    priorities = [a.priority for a in alerts]
    order_map = {"red": 0, "yellow": 1, "info": 2}
    for i in range(len(priorities) - 1):
        assert order_map[priorities[i]] <= order_map[priorities[i + 1]]

    # At least speaker change and numeric fired
    detectors = {a.metadata.get("detector") for a in alerts}
    assert "speaker_change" in detectors
    assert "numeric_patterns" in detectors or "formulaic_phrases" in detectors


# ---------------------------------------------------------------------------
# 9. run_layer0 — boring chunk, no triggers
# ---------------------------------------------------------------------------
def test_run_layer0_empty():
    prev = _chunk("Some text.", speaker="Tim Cook", role="CEO", index=0)
    curr = _chunk("Thank you for that question.", speaker="Tim Cook", role="CEO", index=1)
    alerts = run_layer0(curr, prev, rules=[])
    # Same speaker, no numbers, no phrases → should be empty
    assert alerts == []
