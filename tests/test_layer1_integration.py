from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from src.layer0.structural import run_layer0
from src.layer1.keyword_sentiment import SentimentTracker, run_layer1
from src.models.schemas import AlertRule, MonitorConfig
from src.simulator.transcript_replay import load_transcript

SAMPLE_TRANSCRIPT = Path("data/sample_transcripts/apple_q1_2025_simulated.json")
EXAMPLE_CONFIG = Path("config/example_alert_rules.json")

_QA_SECTIONS = {"qa"}
_NON_QA_SECTIONS = {"opening", "prepared_remarks_ceo", "prepared_remarks_cfo", "closing"}


@pytest.fixture(scope="module")
def rules() -> list[AlertRule]:
    with EXAMPLE_CONFIG.open() as f:
        raw = json.load(f)
    return MonitorConfig(**raw).alert_rules


@pytest.fixture(scope="module")
def pipeline_results(rules):
    """Run every chunk through Layer 0 then Layer 1 and return all results."""
    chunks = load_transcript(SAMPLE_TRANSCRIPT, stream_id="AAPL_Q1_2025")
    tracker = SentimentTracker(window_size=10)

    results = []
    previous = None
    for chunk in chunks:
        l0_alerts = run_layer0(chunk, previous, rules)
        l1_result = run_layer1(chunk, rules, tracker, l0_alerts)
        results.append((chunk, l0_alerts, l1_result))
        previous = chunk

    return results


# ---------------------------------------------------------------------------
# Assertions
# ---------------------------------------------------------------------------

def test_total_layer1_alerts_nonzero(pipeline_results):
    all_l1_alerts = [a for _, _, r in pipeline_results for a in r.alerts]
    assert len(all_l1_alerts) > 0


def test_escalation_count_nonzero(pipeline_results):
    escalated = [r for _, _, r in pipeline_results if r.escalate_to_layer2]
    assert len(escalated) > 0, "Expected at least some chunks to escalate to Layer 2"


def test_keyword_alerts_exist(pipeline_results):
    detectors = {
        a.metadata.get("detector")
        for _, _, r in pipeline_results
        for a in r.alerts
    }
    assert "keyword_match" in detectors


def test_summary(pipeline_results):
    all_l1_alerts = [a for _, _, r in pipeline_results for a in r.alerts]
    escalated = [r for _, _, r in pipeline_results if r.escalate_to_layer2]

    # Sentiment by section (using raw JSON to know section labels)
    with SAMPLE_TRANSCRIPT.open() as f:
        raw_turns = json.load(f)
    chunks = [chunk for chunk, _, _ in pipeline_results]
    results_list = [r for _, _, r in pipeline_results]

    section_scores: dict[str, list[float]] = defaultdict(list)
    for chunk, result, turn in zip(chunks, results_list, raw_turns):
        section = turn.get("section", "unknown")
        section_scores[section].append(result.sentiment["net_score"])

    print(f"\n{'='*60}")
    print(f"Total Layer 1 alerts: {len(all_l1_alerts)}")

    by_detector = Counter(a.metadata.get("detector", "unknown") for a in all_l1_alerts)
    print("\nBy detector:")
    for det, count in sorted(by_detector.items()):
        print(f"  {det}: {count}")

    by_priority = Counter(a.priority for a in all_l1_alerts)
    print("\nBy priority:")
    for p in ["red", "yellow", "info"]:
        print(f"  {p}: {by_priority.get(p, 0)}")

    print(f"\nChunks escalated to Layer 2: {len(escalated)} / {len(pipeline_results)}")

    print("\nAverage sentiment by section:")
    section_order = ["opening", "prepared_remarks_ceo", "prepared_remarks_cfo", "qa", "closing"]
    for section in section_order:
        scores = section_scores.get(section, [])
        if scores:
            avg = sum(scores) / len(scores)
            print(f"  {section}: {avg:+.4f} (n={len(scores)})")

    # Top 3 most negative chunks
    scored = [
        (result.sentiment["net_score"], chunk.speaker_name, chunk.text[:70])
        for chunk, result, _ in zip(
            [c for c, _, _ in pipeline_results],
            results_list,
            raw_turns,
        )
    ]
    scored.sort(key=lambda x: x[0])
    print("\nTop 3 most negative chunks:")
    for score, speaker, text in scored[:3]:
        print(f"  [{score:+.4f}] {speaker}: {text}...")
    print(f"{'='*60}\n")
