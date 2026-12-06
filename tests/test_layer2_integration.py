from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from src.layer0.structural import run_layer0
from src.layer1.keyword_sentiment import SentimentTracker, run_layer1
from src.layer2.llm_analysis import Layer2Analyzer
from src.layer2.mock_llm import MockLLMClient
from src.models.schemas import AlertRule, MonitorConfig
from src.simulator.transcript_replay import load_transcript

SAMPLE_TRANSCRIPT = Path("data/sample_transcripts/apple_q1_2025_simulated.json")
EXAMPLE_CONFIG = Path("config/example_alert_rules.json")


@pytest.fixture(scope="module")
def rules() -> list[AlertRule]:
    with EXAMPLE_CONFIG.open() as f:
        raw = json.load(f)
    return MonitorConfig(**raw).alert_rules


@pytest.fixture(scope="module")
def full_pipeline_results(rules):
    """Run all chunks through Layer 0 → Layer 1 → (escalated) Layer 2."""
    chunks = load_transcript(SAMPLE_TRANSCRIPT, stream_id="AAPL_Q1_2025")
    tracker = SentimentTracker(window_size=10)
    analyzer = Layer2Analyzer()
    analyzer.client = MockLLMClient()

    results = []  # (chunk, l0_alerts, l1_result, l2_result_or_None)
    previous = None

    for chunk in chunks:
        l0_alerts = run_layer0(chunk, previous, rules)
        l1_result = run_layer1(chunk, rules, tracker, l0_alerts)

        l2_result = None
        if l1_result.escalate_to_layer2:
            context_before = chunks[max(0, chunk.chunk_index - 3): chunk.chunk_index]
            context_after = chunks[chunk.chunk_index + 1: chunk.chunk_index + 2]
            l2_result = analyzer.analyze(
                chunk,
                context_before,
                context_after,
                rules,
                l1_result.escalation_reasons,
            )

        results.append((chunk, l0_alerts, l1_result, l2_result))
        previous = chunk

    return results


# ---------------------------------------------------------------------------
# Assertions
# ---------------------------------------------------------------------------

def test_layer2_was_called(full_pipeline_results):
    l2_results = [r for _, _, _, r in full_pipeline_results if r is not None]
    assert len(l2_results) > 0, "Expected at least some chunks to reach Layer 2"


def test_layer2_produces_alerts(full_pipeline_results):
    l2_alerts = [a for _, _, _, r in full_pipeline_results if r for a in r.alerts]
    assert len(l2_alerts) > 0, "Expected Layer 2 to produce at least one alert"


def test_all_layer2_alerts_have_trigger_layer_2(full_pipeline_results):
    for _, _, _, r in full_pipeline_results:
        if r:
            for alert in r.alerts:
                assert alert.trigger_layer == 2


def test_summary(full_pipeline_results):
    chunks_total = len(full_pipeline_results)
    l0_alerts_all = [a for _, l0, _, _ in full_pipeline_results for a in l0]
    l1_alerts_all = [a for _, _, l1, _ in full_pipeline_results for a in l1.alerts]
    l2_results = [r for _, _, _, r in full_pipeline_results if r is not None]
    l2_alerts_all = [a for r in l2_results for a in r.alerts]

    print(f"\n{'='*60}")
    print(f"Pipeline throughput:")
    print(f"  Total chunks processed:        {chunks_total}")
    escalated = sum(1 for _, _, l1, _ in full_pipeline_results if l1.escalate_to_layer2)
    print(f"  Chunks reaching Layer 2:       {escalated}")
    print(f"  Layer 2 calls made:            {len(l2_results)}")

    print(f"\nTotal alerts by layer:")
    print(f"  Layer 0: {len(l0_alerts_all)}")
    print(f"  Layer 1: {len(l1_alerts_all)}")
    print(f"  Layer 2: {len(l2_alerts_all)}")

    class_counts = Counter(r.classification for r in l2_results)
    print(f"\nLayer 2 classifications:")
    for cls in ["red", "yellow", "info", "none"]:
        print(f"  {cls}: {class_counts.get(cls, 0)}")

    red_alerts = [
        (a.headline, a.trigger_text[:60])
        for r in l2_results
        for a in r.alerts
        if a.priority == "red"
    ]
    print(f"\nTop red alerts from Layer 2 (up to 5):")
    for headline, text in red_alerts[:5]:
        print(f"  [RED] {headline}")
        print(f"        \"{text}...\"")
    print(f"{'='*60}\n")
