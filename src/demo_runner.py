"""
Demo Runner — Command-line demo of the full pipeline.

Loads a sample transcript and alert config, runs the pipeline,
and prints results in a readable format.

Usage:
    python -m src.demo_runner
"""
from __future__ import annotations

import json
from pathlib import Path

from src.models.schemas import AlertRule, MonitorConfig
from src.pipeline.orchestrator import PipelineOrchestrator
from src.simulator.transcript_replay import load_transcript

# ANSI colours
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"

_PRIORITY_COLOUR = {"red": RED, "yellow": YELLOW, "info": CYAN}
_PRIORITY_LABEL = {"red": "🔴 RED", "yellow": "🟡 YLW", "info": "ℹ️  INF"}


def _colour(text: str, priority: str) -> str:
    return f"{_PRIORITY_COLOUR.get(priority, '')}{text}{RESET}"


def _divider(char: str = "─", width: int = 80) -> str:
    return char * width


def main() -> None:
    project_root = Path(__file__).parent.parent
    transcript_path = project_root / "data" / "sample_transcripts" / "apple_q1_2025_simulated.json"
    config_path = project_root / "config" / "example_alert_rules.json"

    print(f"\n{BOLD}{'=' * 80}{RESET}")
    print(f"{BOLD}  EARNINGS CALL MONITOR — End-to-End Pipeline Demo{RESET}")
    print(f"{BOLD}{'=' * 80}{RESET}\n")

    # Load config
    with config_path.open() as f:
        config_data = json.load(f)
    monitor_config = MonitorConfig(**config_data)
    print(f"  Config : {monitor_config.company_name} ({monitor_config.ticker})")
    print(f"  Stream : {monitor_config.stream_id}")
    print(f"  Rules  : {len(monitor_config.alert_rules)} alert rules loaded\n")

    # Load transcript (force stream_id to match config)
    chunks = load_transcript(transcript_path, stream_id=monitor_config.stream_id)
    print(f"  Transcript : {len(chunks)} chunks loaded from {transcript_path.name}\n")
    print(_divider())

    # Create orchestrator with mock LLM
    orchestrator = PipelineOrchestrator(
        alert_rules=monitor_config.alert_rules,
        use_mock_llm=True,
        context_window_size=monitor_config.context_window_size,
    )

    # Process stream
    stream_result = orchestrator.process_stream(chunks)

    # -----------------------------------------------------------------------
    # Per-chunk output
    # -----------------------------------------------------------------------
    print(f"\n{BOLD}CHUNK-BY-CHUNK RESULTS{RESET}")
    print(_divider())

    for result in stream_result["results"]:
        chunk = result["chunk"]
        new_alerts = result["new_alerts"]
        escalated = result["escalated"]

        # Chunk header
        role_str = f" ({chunk.speaker_role})" if chunk.speaker_role else ""
        qa_flag = f"{DIM}[Q&A]{RESET}" if chunk.is_qa_section else ""
        esc_flag = f" {YELLOW}↑ESC{RESET}" if escalated else ""
        n_alerts = len(new_alerts)
        alert_str = f" +{n_alerts} alert{'s' if n_alerts != 1 else ''}" if n_alerts else ""

        print(
            f"\n[{chunk.chunk_index:02d}] {BOLD}{chunk.speaker_name}{RESET}{role_str} "
            f"{qa_flag}{esc_flag}{alert_str}"
        )
        print(f"      {DIM}{chunk.text[:80]}{'…' if len(chunk.text) > 80 else ''}{RESET}")

        for alert in new_alerts:
            colour = _PRIORITY_COLOUR.get(alert.priority, "")
            label = _PRIORITY_LABEL.get(alert.priority, alert.priority.upper())
            print(
                f"      {colour}[{label}] L{alert.trigger_layer} "
                f"{alert.trigger_rule_name}: {alert.headline[:70]}{RESET}"
            )

    # -----------------------------------------------------------------------
    # Alert summary
    # -----------------------------------------------------------------------
    summary = stream_result["alert_summary"]
    print(f"\n{_divider('═')}")
    print(f"{BOLD}ALERT SUMMARY{RESET}")
    print(_divider())
    print(f"  Total alerts  : {BOLD}{summary['total']}{RESET}")
    print(
        f"  By priority   : "
        f"{RED}red={summary['by_priority']['red']}{RESET}  "
        f"{YELLOW}yellow={summary['by_priority']['yellow']}{RESET}  "
        f"{CYAN}info={summary['by_priority']['info']}{RESET}"
    )
    print(
        f"  By layer      : "
        f"L0={summary['by_layer'].get(0, 0)}  "
        f"L1={summary['by_layer'].get(1, 0)}  "
        f"L2={summary['by_layer'].get(2, 0)}"
    )
    for stream_id, count in summary["by_stream"].items():
        print(f"  Stream        : {stream_id} → {count} alerts")

    # -----------------------------------------------------------------------
    # Red + yellow alerts detail
    # -----------------------------------------------------------------------
    all_alerts = orchestrator.alert_manager.get_all_alerts()
    notable = [a for a in all_alerts if a.priority in ("red", "yellow")]
    notable.sort(key=lambda a: ({"red": 0, "yellow": 1}[a.priority], a.timestamp))

    if notable:
        print(f"\n{_divider('═')}")
        print(f"{BOLD}RED & YELLOW ALERTS — DETAIL{RESET}")
        print(_divider())
        for alert in notable:
            colour = _PRIORITY_COLOUR[alert.priority]
            print(
                f"\n  {colour}{BOLD}[{alert.priority.upper()}] {alert.trigger_rule_name}{RESET}"
            )
            print(f"  Layer       : {alert.trigger_layer}")
            print(f"  Headline    : {alert.headline}")
            print(f"  Speaker     : {alert.speaker_name}" + (f" ({alert.speaker_role})" if alert.speaker_role else ""))
            print(f"  Text        : {alert.trigger_text[:120]}{'…' if len(alert.trigger_text) > 120 else ''}")
            if alert.context_before:
                print(f"  Ctx before  : {alert.context_before[-1][:80]}…")
            if alert.metadata.get("llm_explanation"):
                print(f"  LLM note    : {alert.metadata['llm_explanation'][:120]}")

    print(f"\n{_divider('═')}\n")


if __name__ == "__main__":
    main()
