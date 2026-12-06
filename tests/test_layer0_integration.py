from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.layer0.structural import run_layer0
from src.models.schemas import AlertRule, MonitorConfig
from src.simulator.transcript_replay import load_transcript

SAMPLE_TRANSCRIPT = Path("data/sample_transcripts/apple_q1_2025_simulated.json")
EXAMPLE_CONFIG = Path("config/example_alert_rules.json")


@pytest.fixture(scope="module")
def rules() -> list[AlertRule]:
    with EXAMPLE_CONFIG.open() as f:
        raw = json.load(f)
    config = MonitorConfig(**raw)
    return config.alert_rules


@pytest.fixture(scope="module")
def all_alerts(rules):
    chunks = load_transcript(SAMPLE_TRANSCRIPT, stream_id="AAPL_Q1_2025")
    alerts = []
    previous = None
    for chunk in chunks:
        alerts.extend(run_layer0(chunk, previous, rules))
        previous = chunk
    return alerts


def test_total_alerts_nonzero(all_alerts):
    assert len(all_alerts) > 0, "Expected at least one alert from the sample transcript"


def test_speaker_change_alert_exists(all_alerts):
    detectors = {a.metadata.get("detector") for a in all_alerts}
    assert "speaker_change" in detectors, "Expected at least one speaker_change alert"


def test_numeric_patterns_alert_exists(all_alerts):
    detectors = {a.metadata.get("detector") for a in all_alerts}
    assert "numeric_patterns" in detectors, "Expected at least one numeric_patterns alert"


def test_session_transition_alert_exists(all_alerts):
    detectors = {a.metadata.get("detector") for a in all_alerts}
    assert "session_transition" in detectors, "Expected at least one session_transition alert"


def test_formulaic_phrases_alert_exists(all_alerts):
    detectors = {a.metadata.get("detector") for a in all_alerts}
    assert "formulaic_phrases" in detectors, "Expected at least one formulaic_phrases alert"


def test_summary(all_alerts):
    from collections import Counter

    print(f"\n{'='*60}")
    print(f"Total Layer 0 alerts: {len(all_alerts)}")
    print(f"{'='*60}")

    by_detector = Counter(a.metadata.get("detector", "unknown") for a in all_alerts)
    print("\nBy detector:")
    for detector, count in sorted(by_detector.items()):
        print(f"  {detector}: {count}")

    by_priority = Counter(a.priority for a in all_alerts)
    print("\nBy priority:")
    for priority in ["red", "yellow", "info"]:
        print(f"  {priority}: {by_priority.get(priority, 0)}")

    print("\nSample alerts (first 5):")
    for alert in all_alerts[:5]:
        print(f"  [{alert.priority.upper()}] {alert.headline[:80]}")
    print(f"{'='*60}\n")
