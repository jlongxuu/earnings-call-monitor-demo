"""
Layer 0: Structural Detection Engine

Detects structural cues in transcript chunks using regex and rule-based logic.
Zero NLP/ML cost — runs on every chunk with negligible latency.

Input: TranscriptChunk + List[AlertRule]
Output: List[AlertOutput] (may be empty if nothing detected)
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.models.schemas import AlertOutput, AlertRule, TranscriptChunk

# ---------------------------------------------------------------------------
# Priority ordering for deduplication / sorting
# ---------------------------------------------------------------------------
_PRIORITY_ORDER = {"red": 0, "yellow": 1, "info": 2}

# ---------------------------------------------------------------------------
# Default numeric patterns (always-on, catch-all for financial figures)
# ---------------------------------------------------------------------------
_DEFAULT_NUMERIC_PATTERNS = [
    r"\$[\d,]+(?:\.\d+)?\s*(?:billion|million|trillion|B|M|T)\b",  # $124.3 billion
    r"\$[\d,]+(?:\.\d+)?",                                          # $2.40
    r"\b\d+(?:\.\d+)?\s*percent\b",                                 # 46.9 percent
    r"\b\d+(?:\.\d+)?%",                                            # 46.9%
    r"\b(?:grew|up|down|declined|increased|decreased|fell)\s+\d+(?:\.\d+)?%",  # grew 4%
]

# ---------------------------------------------------------------------------
# Built-in formulaic phrase dictionaries
# ---------------------------------------------------------------------------
_HIGH_SIGNIFICANCE_PHRASES = [
    "raised guidance",
    "lowered guidance",
    "revised upward",
    "revised downward",
    "beat expectations",
    "missed expectations",
    "above consensus",
    "below consensus",
    "profit warning",
]

_MEDIUM_SIGNIFICANCE_PHRASES = [
    "looking ahead",
    "going forward",
    "we expect",
    "on track",
    "well positioned",
    "headwinds",
    "tailwinds",
    "macro environment",
    "foreign exchange",
    "fx impact",
]

# ---------------------------------------------------------------------------
# Session transition patterns
# ---------------------------------------------------------------------------
_QA_START_PATTERNS = [
    r"open\s+(?:the\s+call\s+to|it\s+up\s+for)\s+questions",
    r"q&a",
    r"first\s+question",
    r"open\s+(?:the\s+)?line\s+for\s+questions",
    r"take\s+(?:your\s+)?questions",
]
_OPERATOR_PATTERNS = [
    r"our\s+(?:next|first|final)\s+question\s+comes\s+from",
    r"we'?ll?\s+take\s+our\s+next\s+question",
]
_CLOSING_PATTERNS = [
    r"concludes\s+today'?s\s+(?:conference\s+)?call",
    r"thank\s+you\s+for\s+(?:joining|your\s+participation)",
    r"this\s+concludes",
]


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
        trigger_layer=0,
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
# Detector 1: Speaker change
# ---------------------------------------------------------------------------
def detect_speaker_change(
    current_chunk: TranscriptChunk,
    previous_chunk: Optional[TranscriptChunk],
    rules: List[AlertRule],
) -> List[AlertOutput]:
    if previous_chunk is None:
        return []
    if current_chunk.speaker_name == previous_chunk.speaker_name:
        return []

    alerts: List[AlertOutput] = []
    speaker_change_rules = [
        r for r in rules if r.enabled and r.rule_type == "speaker_change"
        and (r.stream_id == "*" or r.stream_id == current_chunk.stream_id)
    ]

    for rule in speaker_change_rules:
        if rule.speaker_filter:
            current_role = current_chunk.speaker_role or ""
            if not any(sf.lower() in current_role.lower() for sf in rule.speaker_filter):
                continue

        headline = (
            f"Speaker change: {current_chunk.speaker_name}"
            + (f" ({current_chunk.speaker_role})" if current_chunk.speaker_role else "")
            + " now speaking"
        )
        alerts.append(
            _make_alert(
                stream_id=current_chunk.stream_id,
                priority=rule.priority,
                rule_id=rule.rule_id,
                rule_name=rule.rule_name,
                headline=headline,
                chunk=current_chunk,
                metadata={
                    "previous_speaker": previous_chunk.speaker_name,
                    "current_speaker": current_chunk.speaker_name,
                    "detector": "speaker_change",
                },
            )
        )

    return alerts


# ---------------------------------------------------------------------------
# Detector 2: Numeric patterns
# ---------------------------------------------------------------------------
def detect_numeric_patterns(
    chunk: TranscriptChunk,
    rules: List[AlertRule],
) -> List[AlertOutput]:
    alerts: List[AlertOutput] = []
    text = chunk.text

    # Rule-specific numeric detection
    numeric_rules = [
        r for r in rules if r.enabled and r.rule_type == "numeric_threshold"
        and (r.stream_id == "*" or r.stream_id == chunk.stream_id)
        and r.numeric_patterns
    ]

    rule_fired = False
    for rule in numeric_rules:
        matched: List[str] = []
        for pattern in (rule.numeric_patterns or []):
            matched.extend(re.findall(pattern, text, re.IGNORECASE))

        # Honour keyword guard if the rule defines keywords
        if rule.keywords:
            if not any(kw.lower() in text.lower() for kw in rule.keywords):
                continue

        if matched:
            rule_fired = True
            headline = f"Numeric: {', '.join(matched)} (rule: {rule.rule_name})"
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority=rule.priority,
                    rule_id=rule.rule_id,
                    rule_name=rule.rule_name,
                    headline=headline,
                    chunk=chunk,
                    metadata={
                        "matched_numbers": matched,
                        "detector": "numeric_patterns",
                    },
                )
            )

    # Always-on default numeric catch-all (only when no specific rule fired)
    if not rule_fired:
        default_matches: List[str] = []
        for pattern in _DEFAULT_NUMERIC_PATTERNS:
            default_matches.extend(re.findall(pattern, text, re.IGNORECASE))

        if default_matches:
            headline = f"Numeric: {', '.join(default_matches)}"
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority="info",
                    rule_id="__default_numeric__",
                    rule_name="Default numeric detection",
                    headline=headline,
                    chunk=chunk,
                    metadata={
                        "matched_numbers": default_matches,
                        "detector": "numeric_patterns",
                    },
                )
            )

    return alerts


# ---------------------------------------------------------------------------
# Detector 3: Session transitions (always-on)
# ---------------------------------------------------------------------------
def detect_session_transition(
    current_chunk: TranscriptChunk,
    previous_chunk: Optional[TranscriptChunk],  # noqa: ARG001 — reserved for future use
    rules: List[AlertRule],  # noqa: ARG001 — reserved for future rule-gating
) -> List[AlertOutput]:
    alerts: List[AlertOutput] = []
    text = current_chunk.text

    def _check(patterns: List[str], transition_type: str, headline: str) -> None:
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                alerts.append(
                    _make_alert(
                        stream_id=current_chunk.stream_id,
                        priority="info",
                        rule_id="__session_transition__",
                        rule_name="Session transition",
                        headline=headline,
                        chunk=current_chunk,
                        metadata={
                            "transition_type": transition_type,
                            "detector": "session_transition",
                        },
                    )
                )
                return  # one alert per category per chunk

    _check(_QA_START_PATTERNS, "qa_start", "Session transition: Q&A section begins")
    _check(_OPERATOR_PATTERNS, "operator_next_question", "Session transition: Operator introducing next question")
    _check(_CLOSING_PATTERNS, "closing", "Session transition: Call closing")

    return alerts


# ---------------------------------------------------------------------------
# Detector 4: Formulaic phrases and keyword rules
# ---------------------------------------------------------------------------
def detect_formulaic_phrases(
    chunk: TranscriptChunk,
    rules: List[AlertRule],
) -> List[AlertOutput]:
    alerts: List[AlertOutput] = []
    text = chunk.text
    text_lower = text.lower()

    # Built-in high-significance phrases
    for phrase in _HIGH_SIGNIFICANCE_PHRASES:
        if phrase in text_lower:
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority="yellow",
                    rule_id="__formulaic_high__",
                    rule_name="High-significance phrase",
                    headline=f"Keyword match: '{phrase}' detected",
                    chunk=chunk,
                    metadata={
                        "matched_keywords": [phrase],
                        "detector": "formulaic_phrases",
                    },
                )
            )

    # Built-in medium-significance phrases
    for phrase in _MEDIUM_SIGNIFICANCE_PHRASES:
        if phrase in text_lower:
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority="info",
                    rule_id="__formulaic_medium__",
                    rule_name="Medium-significance phrase",
                    headline=f"Keyword match: '{phrase}' detected",
                    chunk=chunk,
                    metadata={
                        "matched_keywords": [phrase],
                        "detector": "formulaic_phrases",
                    },
                )
            )

    # Rule-defined keyword matching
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
            headline = f"Keywords: {', '.join(matched)} (rule: {rule.rule_name})"
            alerts.append(
                _make_alert(
                    stream_id=chunk.stream_id,
                    priority=rule.priority,
                    rule_id=rule.rule_id,
                    rule_name=rule.rule_name,
                    headline=headline,
                    chunk=chunk,
                    metadata={
                        "matched_keywords": matched,
                        "detector": "formulaic_phrases",
                    },
                )
            )

    return alerts


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def run_layer0(
    chunk: TranscriptChunk,
    previous_chunk: Optional[TranscriptChunk],
    rules: List[AlertRule],
) -> List[AlertOutput]:
    """Run all Layer 0 detectors, deduplicate, and return alerts sorted by priority."""
    raw_alerts: List[AlertOutput] = []
    raw_alerts.extend(detect_speaker_change(chunk, previous_chunk, rules))
    raw_alerts.extend(detect_numeric_patterns(chunk, rules))
    raw_alerts.extend(detect_session_transition(chunk, previous_chunk, rules))
    raw_alerts.extend(detect_formulaic_phrases(chunk, rules))

    # Deduplication: for same (rule_id, trigger_text) keep highest-priority alert
    seen: Dict[str, AlertOutput] = {}
    for alert in raw_alerts:
        key = f"{alert.trigger_rule_id}::{alert.trigger_text[:80]}"
        if key not in seen:
            seen[key] = alert
        else:
            if _PRIORITY_ORDER[alert.priority] < _PRIORITY_ORDER[seen[key].priority]:
                seen[key] = alert

    deduped = list(seen.values())
    deduped.sort(key=lambda a: _PRIORITY_ORDER[a.priority])
    return deduped
