from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.layer1.keyword_sentiment import (
    SentimentTracker,
    detect_keywords,
    detect_sentiment_shift,
    decide_escalation,
    run_layer1,
)
from src.layer1.lm_dictionary import score_sentiment
from src.models.schemas import AlertOutput, AlertRule, TranscriptChunk

_TS = datetime(2025, 1, 30, 21, 0, 0, tzinfo=timezone.utc)
_STREAM = "AAPL_Q1_2025"


def _chunk(text: str, speaker: str = "Tim Cook", role: str = "CEO",
           index: int = 0, is_qa: bool = False) -> TranscriptChunk:
    return TranscriptChunk(
        stream_id=_STREAM,
        chunk_index=index,
        timestamp=_TS,
        speaker_name=speaker,
        speaker_role=role,
        text=text,
        is_qa_section=is_qa,
    )


def _red_alert(chunk: TranscriptChunk) -> AlertOutput:
    return AlertOutput(
        alert_id="abc123",
        timestamp=_TS,
        stream_id=chunk.stream_id,
        priority="red",
        trigger_layer=0,
        trigger_rule_id="r_red",
        trigger_rule_name="Red rule",
        headline="Red alert",
        trigger_text=chunk.text,
        context_before=[],
        context_after=[],
        speaker_name=chunk.speaker_name,
        metadata={},
    )


# ---------------------------------------------------------------------------
# 1. LM sentiment — positive text
# ---------------------------------------------------------------------------
def test_lm_sentiment_positive():
    result = score_sentiment(
        "We delivered record growth and strong profits, exceeding expectations with impressive momentum."
    )
    assert result["net_score"] > 0
    assert result["positive_count"] > result["negative_count"]


# ---------------------------------------------------------------------------
# 2. LM sentiment — negative text
# ---------------------------------------------------------------------------
def test_lm_sentiment_negative():
    result = score_sentiment(
        "We suffered significant losses, with declining revenue and disappointing margins amid headwinds."
    )
    assert result["net_score"] < 0
    assert result["negative_count"] > result["positive_count"]


# ---------------------------------------------------------------------------
# 3. LM sentiment — neutral text
# ---------------------------------------------------------------------------
def test_lm_sentiment_neutral():
    result = score_sentiment("The meeting starts at three o'clock in the afternoon.")
    assert result["net_score"] == 0.0
    assert result["total_sentiment_words"] == 0


# ---------------------------------------------------------------------------
# 4. LM matched words returned correctly
# ---------------------------------------------------------------------------
def test_lm_matched_words():
    result = score_sentiment("Revenue growth exceeded expectations despite rising losses.")
    assert "growth" in result["positive_words"] or "exceeded" in result["positive_words"]
    assert "losses" in result["negative_words"]


# ---------------------------------------------------------------------------
# 5. SentimentTracker — anomaly detection after stable window
# ---------------------------------------------------------------------------
def test_sentiment_tracker_trend():
    tracker = SentimentTracker(window_size=10)
    stream = "TEST"
    # Feed 5 stable positive scores
    for _ in range(5):
        tracker.update(stream, {"net_score": 0.10})
    # One very negative score
    result = tracker.update(stream, {"net_score": -0.50})
    assert result["is_anomaly"] is True
    assert result["trend"] == "declining"


# ---------------------------------------------------------------------------
# 6. SentimentTracker — stable trend
# ---------------------------------------------------------------------------
def test_sentiment_tracker_stable():
    tracker = SentimentTracker(window_size=10)
    stream = "TEST2"
    for _ in range(5):
        result = tracker.update(stream, {"net_score": 0.05})
    assert result["trend"] == "stable"
    assert result["is_anomaly"] is False


# ---------------------------------------------------------------------------
# 7. Keyword detection — both keywords present
# ---------------------------------------------------------------------------
def test_keyword_detection():
    rule = AlertRule(
        rule_id="r_kw",
        rule_name="iPhone demand",
        stream_id=_STREAM,
        priority="red",
        rule_type="keyword",
        keywords=["iPhone", "demand"],
    )
    chunk = _chunk("iPhone demand was strong across all major markets.")
    alerts = detect_keywords(chunk, [rule])
    assert len(alerts) == 1
    assert "iPhone" in alerts[0].metadata["matched_keywords"]
    assert alerts[0].trigger_layer == 1


# ---------------------------------------------------------------------------
# 8. Keyword phrase matching
# ---------------------------------------------------------------------------
def test_keyword_phrase_match():
    rule = AlertRule(
        rule_id="r_phrase",
        rule_name="Raised guidance",
        stream_id=_STREAM,
        priority="red",
        rule_type="keyword",
        keywords=["raised guidance"],
    )
    chunk = _chunk("We raised guidance for the fiscal second quarter.")
    alerts = detect_keywords(chunk, [rule])
    assert len(alerts) == 1
    assert "raised guidance" in alerts[0].metadata["matched_keywords"]


# ---------------------------------------------------------------------------
# 9. Keyword speaker filter — wrong role, no alert
# ---------------------------------------------------------------------------
def test_keyword_speaker_filter():
    rule = AlertRule(
        rule_id="r_cfo",
        rule_name="CFO guidance",
        stream_id=_STREAM,
        priority="yellow",
        rule_type="keyword",
        keywords=["guidance", "outlook"],
        speaker_filter=["CFO"],
    )
    chunk = _chunk("We reiterate our guidance and outlook for the year.", role="CEO")
    alerts = detect_keywords(chunk, [rule])
    assert alerts == []


# ---------------------------------------------------------------------------
# 10. Escalation — red Layer 0 alert
# ---------------------------------------------------------------------------
def test_escalation_red_alert():
    chunk = _chunk("Revenue came in slightly below expectations.")
    sentiment = score_sentiment(chunk.text)
    tracker = SentimentTracker()
    trend = tracker.update(_STREAM, sentiment)

    should, reasons = decide_escalation(chunk, sentiment, trend, [_red_alert(chunk)], [], [])
    assert should is True
    assert any("red" in r.lower() for r in reasons)


# ---------------------------------------------------------------------------
# 11. Escalation — sentiment anomaly
# ---------------------------------------------------------------------------
def test_escalation_anomaly():
    tracker = SentimentTracker(window_size=10)
    stream = "AAPL_Q1_2025"
    for _ in range(5):
        tracker.update(stream, {"net_score": 0.10})
    bad_sentiment = {"net_score": -0.80, "negative_words": [], "positive_words": []}
    trend = tracker.update(stream, bad_sentiment)

    chunk = _chunk("Things are not going well at all.")
    should, reasons = decide_escalation(chunk, bad_sentiment, trend, [], [], [])
    assert should is True
    assert any("anomaly" in r.lower() for r in reasons)


# ---------------------------------------------------------------------------
# 12. Escalation — no trigger
# ---------------------------------------------------------------------------
def test_escalation_no_trigger():
    tracker = SentimentTracker()
    chunk = _chunk("Thank you for that question.")
    sentiment = score_sentiment(chunk.text)
    trend = tracker.update(_STREAM, sentiment)

    should, reasons = decide_escalation(chunk, sentiment, trend, [], [], [])
    assert should is False
    assert reasons == []


# ---------------------------------------------------------------------------
# 13. run_layer1 integration
# ---------------------------------------------------------------------------
def test_run_layer1_integration():
    rule = AlertRule(
        rule_id="r_kw2",
        rule_name="Guidance alert",
        stream_id=_STREAM,
        priority="red",
        rule_type="keyword",
        keywords=["guidance", "outlook"],
    )
    tracker = SentimentTracker()
    chunk = _chunk(
        "We are raising guidance and our outlook remains strong despite some headwinds."
    )
    result = run_layer1(chunk, [rule], tracker)

    assert result.chunk is chunk
    assert "net_score" in result.sentiment
    assert isinstance(result.alerts, list)
    assert isinstance(result.escalate_to_layer2, bool)
    assert isinstance(result.escalation_reasons, list)

    kw_alerts = [a for a in result.alerts if a.metadata.get("detector") == "keyword_match"]
    assert len(kw_alerts) >= 1
    assert any(kw in kw_alerts[0].metadata["matched_keywords"] for kw in ["guidance", "outlook"])
