"""
Layer 1: Keyword Matching + Sentiment Analysis Engine

Runs on every transcript chunk. Provides:
1. Sentiment scoring via Loughran-McDonald dictionary
2. Sliding window sentiment trend tracking
3. Keyword matching against analyst-defined rules
4. Escalation decisions for Layer 2

Input: TranscriptChunk + List[AlertRule] + sentiment history
Output: Layer1Result (enrichment data + alerts + escalation flag)
"""
from __future__ import annotations

import math
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.layer1.lm_dictionary import score_sentiment
from src.models.schemas import AlertOutput, AlertRule, TranscriptChunk

# ---------------------------------------------------------------------------
# Layer1Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class Layer1Result:
    chunk: TranscriptChunk
    sentiment: Dict
    alerts: List[AlertOutput]
    escalate_to_layer2: bool
    escalation_reasons: List[str]


# ---------------------------------------------------------------------------
# SentimentTracker
# ---------------------------------------------------------------------------

class SentimentTracker:
    def __init__(self, window_size: int = 10) -> None:
        self._window_size = window_size
        self._windows: Dict[str, deque] = {}

    def update(self, stream_id: str, sentiment: Dict) -> Dict:
        """Add new sentiment score and return trend analysis."""
        if stream_id not in self._windows:
            self._windows[stream_id] = deque(maxlen=self._window_size)

        window = self._windows[stream_id]
        current_score = sentiment["net_score"]
        prev_score = window[-1] if window else current_score
        window.append(current_score)

        scores = list(window)
        window_avg = sum(scores) / len(scores)

        if len(scores) >= 2:
            variance = sum((s - window_avg) ** 2 for s in scores) / len(scores)
            window_std = math.sqrt(variance)
        else:
            window_std = 0.0

        score_change = current_score - prev_score

        if abs(score_change) < 0.05:
            trend = "stable"
        elif score_change >= 0.05:
            trend = "improving"
        else:
            trend = "declining"

        is_anomaly = (
            len(scores) >= 3
            and window_std > 0
            and abs(current_score - window_avg) > 2 * window_std
        )

        return {
            "current_score": current_score,
            "window_avg": round(window_avg, 4),
            "window_std": round(window_std, 4),
            "score_change": round(score_change, 4),
            "trend": trend,
            "is_anomaly": is_anomaly,
            "window_scores": scores,
        }

    def reset(self, stream_id: str) -> None:
        """Clear history for a stream."""
        self._windows.pop(stream_id, None)


# ---------------------------------------------------------------------------
# Helper: build AlertOutput
# ---------------------------------------------------------------------------

def _make_alert(
    *,
    stream_id: str,
    priority: str,
    rule_id: str,
    rule_name: str,
    headline: str,
    chunk: TranscriptChunk,
    metadata: Dict,
) -> AlertOutput:
    return AlertOutput(
        alert_id=uuid.uuid4().hex[:12],
        timestamp=datetime.now(tz=timezone.utc),
        stream_id=stream_id,
        priority=priority,
        trigger_layer=1,
        trigger_rule_id=rule_id,
        trigger_rule_name=rule_name,
        headline=headline,
        trigger_text=chunk.text,
        context_before=[],
        context_after=[],
        speaker_name=chunk.speaker_name,
        speaker_role=chunk.speaker_role,
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# Detector 1: Keyword matching
# ---------------------------------------------------------------------------

def detect_keywords(
    chunk: TranscriptChunk,
    rules: List[AlertRule],
) -> List[AlertOutput]:
    alerts: List[AlertOutput] = []
    text_lower = chunk.text.lower()

    keyword_rules = [
        r for r in rules if r.enabled and r.rule_type == "keyword"
        and (r.stream_id == "*" or r.stream_id == chunk.stream_id)
        and r.keywords
    ]

    for rule in keyword_rules:
        if rule.speaker_filter:
            current_role = chunk.speaker_role or ""
            if not any(sf.lower() in current_role.lower() for sf in rule.speaker_filter):
                continue

        matched = [kw for kw in (rule.keywords or []) if kw.lower() in text_lower]
        if matched:
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority=rule.priority,
                    rule_id=rule.rule_id,
                    rule_name=rule.rule_name,
                    headline=f"Keywords: {', '.join(matched)} (rule: {rule.rule_name})",
                    chunk=chunk,
                    metadata={
                        "matched_keywords": matched,
                        "detector": "keyword_match",
                        "topic_description": rule.topic_description,
                    },
                )
            )

    return alerts


# ---------------------------------------------------------------------------
# Detector 2: Sentiment shift
# ---------------------------------------------------------------------------

def detect_sentiment_shift(
    chunk: TranscriptChunk,
    sentiment: Dict,
    trend: Dict,
    rules: List[AlertRule],
) -> List[AlertOutput]:
    alerts: List[AlertOutput] = []

    sentiment_rules = [
        r for r in rules if r.enabled and r.rule_type == "sentiment_shift"
        and (r.stream_id == "*" or r.stream_id == chunk.stream_id)
    ]

    for rule in sentiment_rules:
        threshold_breach = (
            rule.sentiment_threshold is not None
            and sentiment["net_score"] < rule.sentiment_threshold
        )
        if trend["is_anomaly"] or threshold_breach:
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority=rule.priority,
                    rule_id=rule.rule_id,
                    rule_name=rule.rule_name,
                    headline=(
                        f"Sentiment shift: score={sentiment['net_score']:.3f}, "
                        f"trend={trend['trend']}, anomaly={trend['is_anomaly']}"
                    ),
                    chunk=chunk,
                    metadata={
                        "net_score": sentiment["net_score"],
                        "trend": trend["trend"],
                        "is_anomaly": trend["is_anomaly"],
                        "window_avg": trend["window_avg"],
                        "score_change": trend["score_change"],
                        "negative_words": sentiment["negative_words"],
                        "detector": "sentiment_shift",
                    },
                )
            )

    # Built-in safety net: anomaly alert even without a defined rule
    if trend["is_anomaly"] and not any(
        r.rule_type == "sentiment_shift" for r in rules if r.enabled
    ):
        alerts.append(
            _make_alert(
                stream_id=chunk.stream_id,
                priority="yellow",
                rule_id="__sentiment_anomaly__",
                rule_name="Sentiment anomaly (built-in)",
                headline=(
                    f"Sentiment anomaly: score={sentiment['net_score']:.3f} "
                    f"vs window avg={trend['window_avg']:.3f}"
                ),
                chunk=chunk,
                metadata={
                    "net_score": sentiment["net_score"],
                    "trend": trend["trend"],
                    "is_anomaly": True,
                    "window_avg": trend["window_avg"],
                    "score_change": trend["score_change"],
                    "detector": "sentiment_shift",
                },
            )
        )

    return alerts


# ---------------------------------------------------------------------------
# Escalation logic
# ---------------------------------------------------------------------------

def decide_escalation(
    chunk: TranscriptChunk,
    sentiment: Dict,
    trend: Dict,
    layer0_alerts: List[AlertOutput],
    layer1_alerts: List[AlertOutput],
    rules: List[AlertRule],
) -> Tuple[bool, List[str]]:
    reasons: List[str] = []

    # 1. Layer 0 produced a red alert for this chunk
    if any(a.priority == "red" for a in layer0_alerts):
        reasons.append("Layer 0 red-priority alert fired")

    # 2. Sentiment anomaly
    if trend["is_anomaly"]:
        reasons.append(f"Sentiment anomaly detected (score={sentiment['net_score']:.3f})")

    # 3. Strongly negative net score
    if sentiment["net_score"] < -0.3:
        reasons.append(f"Strongly negative sentiment (score={sentiment['net_score']:.3f})")

    # 4. A keyword rule with a topic_description was triggered
    for alert in layer1_alerts:
        if (
            alert.metadata.get("detector") == "keyword_match"
            and alert.metadata.get("topic_description")
        ):
            reasons.append(
                f"Keyword rule '{alert.trigger_rule_name}' has topic_description — LLM confirmation needed"
            )
            break

    # 5. Q&A section + executive speaker + declining sentiment
    exec_roles = {"ceo", "cfo", "president", "coo"}
    current_role = (chunk.speaker_role or "").lower()
    if (
        chunk.is_qa_section
        and any(role in current_role for role in exec_roles)
        and trend["trend"] == "declining"
    ):
        reasons.append("Q&A executive speaker with declining sentiment")

    # 6. Topic rules with partial keyword match
    topic_rules = [
        r for r in rules if r.enabled and r.rule_type == "topic"
        and (r.stream_id == "*" or r.stream_id == chunk.stream_id)
        and r.keywords
    ]
    text_lower = chunk.text.lower()
    for rule in topic_rules:
        hits = [kw for kw in (rule.keywords or []) if kw.lower() in text_lower]
        if len(hits) >= 2:
            reasons.append(
                f"Topic rule '{rule.rule_name}' partial match ({len(hits)} keywords) — LLM confirmation needed"
            )

    return bool(reasons), reasons


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run_layer1(
    chunk: TranscriptChunk,
    rules: List[AlertRule],
    sentiment_tracker: SentimentTracker,
    layer0_alerts: Optional[List[AlertOutput]] = None,
) -> Layer1Result:
    """
    Run Layer 1 analysis on a single chunk.

    Args:
        chunk: the transcript chunk to analyze
        rules: analyst-defined alert rules
        sentiment_tracker: shared sentiment tracker (maintains state across chunks)
        layer0_alerts: alerts from Layer 0 for this same chunk (used for escalation logic)

    Returns:
        Layer1Result with sentiment data, alerts, and escalation decision
    """
    if layer0_alerts is None:
        layer0_alerts = []

    # 1. Score sentiment
    sentiment = score_sentiment(chunk.text)

    # 2. Update tracker, get trend
    trend = sentiment_tracker.update(chunk.stream_id, sentiment)

    # 3. Keyword detection
    kw_alerts = detect_keywords(chunk, rules)

    # 4. Sentiment shift detection
    ss_alerts = detect_sentiment_shift(chunk, sentiment, trend, rules)

    all_alerts = kw_alerts + ss_alerts

    # 5. Escalation decision
    should_escalate, reasons = decide_escalation(
        chunk, sentiment, trend, layer0_alerts, all_alerts, rules
    )

    return Layer1Result(
        chunk=chunk,
        sentiment=sentiment,
        alerts=all_alerts,
        escalate_to_layer2=should_escalate,
        escalation_reasons=reasons,
    )
