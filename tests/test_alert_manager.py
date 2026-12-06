"""
Tests for AlertManager (src/pipeline/alert_manager.py).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.models.schemas import AlertOutput, TranscriptChunk
from src.pipeline.alert_manager import AlertManager


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _chunk(index: int, text: str, stream_id: str = "TEST_Q1_2025") -> TranscriptChunk:
    return TranscriptChunk(
        stream_id=stream_id,
        chunk_index=index,
        timestamp=datetime(2025, 1, 30, 21, index, tzinfo=timezone.utc),
        speaker_name="Speaker",
        speaker_role="CFO",
        text=text,
    )


def _alert(
    rule_id: str,
    text: str,
    priority: str = "info",
    layer: int = 0,
    stream_id: str = "TEST_Q1_2025",
) -> AlertOutput:
    return AlertOutput(
        alert_id=f"{rule_id}_{layer}",
        timestamp=datetime.now(tz=timezone.utc),
        stream_id=stream_id,
        priority=priority,
        trigger_layer=layer,
        trigger_rule_id=rule_id,
        trigger_rule_name=f"Rule {rule_id}",
        headline=f"Alert from {rule_id}",
        trigger_text=text,
        context_before=[],
        context_after=[],
        speaker_name="Speaker",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_deduplication():
    """Two alerts with same rule_id and trigger_text → only one kept."""
    mgr = AlertManager()
    chunk = _chunk(0, "revenue beat expectations")
    mgr.add_chunk_to_buffer(chunk)

    a1 = _alert("rule_001", chunk.text, priority="info", layer=0)
    a2 = _alert("rule_001", chunk.text, priority="info", layer=0)

    new = mgr.process_alerts(chunk, [a1], [], [a2])
    assert len(new) == 1
    assert len(mgr.get_all_alerts()) == 1


def test_priority_resolution():
    """Same dedup key, one yellow one red → red kept."""
    mgr = AlertManager()
    chunk = _chunk(0, "guidance revised downward")
    mgr.add_chunk_to_buffer(chunk)

    yellow = _alert("rule_001", chunk.text, priority="yellow", layer=0)
    red = _alert("rule_001", chunk.text, priority="red", layer=1)

    mgr.process_alerts(chunk, [yellow], [red], [])
    alerts = mgr.get_all_alerts()
    assert len(alerts) == 1
    assert alerts[0].priority == "red"


def test_layer_resolution():
    """Same dedup key and priority, Layer 0 vs Layer 2 → Layer 2 kept."""
    mgr = AlertManager()
    chunk = _chunk(0, "revenue guidance")
    mgr.add_chunk_to_buffer(chunk)

    l0 = _alert("rule_001", chunk.text, priority="yellow", layer=0)
    l2 = _alert("rule_001", chunk.text, priority="yellow", layer=2)

    mgr.process_alerts(chunk, [l0], [], [l2])
    alerts = mgr.get_all_alerts()
    assert len(alerts) == 1
    assert alerts[0].trigger_layer == 2


def test_context_before():
    """Process 3 chunks, alert on chunk 3 → context_before has chunk 1 and 2 text."""
    mgr = AlertManager(context_window_size=5)

    c1 = _chunk(0, "First chunk text")
    c2 = _chunk(1, "Second chunk text")
    c3 = _chunk(2, "Third chunk with alert")

    mgr.add_chunk_to_buffer(c1)
    mgr.add_chunk_to_buffer(c2)
    mgr.add_chunk_to_buffer(c3)

    alert = _alert("rule_001", c3.text)
    new = mgr.process_alerts(c3, [alert], [], [])

    assert len(new) == 1
    ctx = new[0].context_before
    assert c1.text in ctx
    assert c2.text in ctx
    # Current chunk text should NOT be in context_before
    assert c3.text not in ctx


def test_context_after_filling():
    """Alert on chunk 2, then process chunks 3,4,5 → context_after filled."""
    mgr = AlertManager(context_window_size=3)

    c2 = _chunk(1, "Alert chunk text")
    mgr.add_chunk_to_buffer(c2)
    alert = _alert("rule_001", c2.text)
    mgr.process_alerts(c2, [alert], [], [])

    # Simulate subsequent chunks arriving
    c3 = _chunk(2, "After chunk 3")
    c4 = _chunk(3, "After chunk 4")
    c5 = _chunk(4, "After chunk 5")

    for chunk in [c3, c4, c5]:
        mgr.fill_context_after(chunk)

    stored = mgr.get_all_alerts()[0]
    assert c3.text in stored.context_after
    assert c4.text in stored.context_after
    assert len(stored.context_after) <= 3  # capped at context_window_size


def test_get_alerts_by_priority():
    """Add mixed alerts → filter by 'red' returns only red."""
    mgr = AlertManager()

    for i, priority in enumerate(["red", "yellow", "info", "red"]):
        c = _chunk(i, f"chunk text {i}")
        mgr.add_chunk_to_buffer(c)
        a = _alert(f"rule_{i:03d}", c.text, priority=priority)
        mgr.process_alerts(c, [a], [], [])

    red_alerts = mgr.get_alerts_by_priority("red")
    assert all(a.priority == "red" for a in red_alerts)
    assert len(red_alerts) == 2

    yellow_alerts = mgr.get_alerts_by_priority("yellow")
    assert len(yellow_alerts) == 1


def test_get_alert_summary():
    """Verify summary counts are correct."""
    mgr = AlertManager()
    priorities = ["red", "yellow", "info", "red", "info"]

    for i, p in enumerate(priorities):
        layer = i % 3
        c = _chunk(i, f"text {i}")
        mgr.add_chunk_to_buffer(c)
        a = _alert(f"rule_{i:03d}", c.text, priority=p, layer=layer)
        mgr.process_alerts(c, [a], [], [])

    summary = mgr.get_alert_summary()
    assert summary["total"] == 5
    assert summary["by_priority"]["red"] == 2
    assert summary["by_priority"]["yellow"] == 1
    assert summary["by_priority"]["info"] == 2
    assert len(summary["red_alerts"]) == 2
    assert all(a.priority == "red" for a in summary["red_alerts"])


def test_multi_stream_isolation():
    """Alerts from stream A don't get stream B's context."""
    mgr = AlertManager(context_window_size=5)

    ca1 = _chunk(0, "Stream A chunk 1", stream_id="AAPL_Q1_2025")
    ca2 = _chunk(1, "Stream A chunk 2", stream_id="AAPL_Q1_2025")
    cb1 = _chunk(0, "Stream B chunk 1", stream_id="MSFT_Q1_2025")

    for c in [ca1, ca2, cb1]:
        mgr.add_chunk_to_buffer(c)

    # Alert on stream A chunk 2
    alert_a = _alert("rule_001", ca2.text, stream_id="AAPL_Q1_2025")
    new_a = mgr.process_alerts(ca2, [alert_a], [], [])

    assert len(new_a) == 1
    ctx = new_a[0].context_before
    # Stream B text must not appear in stream A's context
    assert cb1.text not in ctx
    assert ca1.text in ctx
