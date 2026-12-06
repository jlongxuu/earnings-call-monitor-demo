# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Real-time multi-stream earnings call monitoring tool with personalized alerting for hedge fund analysts. The system ingests live transcript streams, runs them through a 3-layer detection pipeline, and fires alerts based on analyst-defined rules.

## Tech Stack

- Python 3.11+
- Pydantic v2 for all data models
- OpenAI / Anthropic SDKs for Layer 2 LLM calls (optional — mock available for testing)

## LLM Configuration (Layer 2)

- Set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` as environment variables before running the full pipeline.
- Default LLM: `gpt-4o-mini` via `LLMConfig` in `src/layer2/llm_client.py`. Change `provider` and `model` fields to switch providers.
- For testing without API keys, use `MockLLMClient` from `src/layer2/mock_llm.py` — it classifies prompts by keyword matching with no network calls.

## Architecture

The pipeline processes `TranscriptChunk` objects through three sequential detection layers:

- **Layer 0** (`src/layer0/`) — Structural / regex detection: fast pattern matching, speaker change detection, numeric threshold triggers
- **Layer 1** (`src/layer1/`) — Keyword + sentiment NLP: keyword matching with optional speaker filters, sentiment scoring
- **Layer 2** (`src/layer2/`) — LLM deep analysis: topic-level understanding using natural language rule descriptions

Alerts produced by any layer are `AlertOutput` objects routed through the **pipeline** (`src/pipeline/`) to the UI and notification system.

## Key Files

- `src/models/schemas.py` — All data contracts (`TranscriptChunk`, `AlertRule`, `AlertOutput`, `MonitorConfig`). Every module in the system reads/writes these types.
- `config/example_alert_rules.json` — Sample `MonitorConfig` for an Apple earnings call showing all rule types.
- `src/simulator/` — Transcript replay for local development and testing.
- `src/ui/dashboard.py` — Streamlit dashboard. Run with `streamlit run src/ui/dashboard.py`.
- `src/demo_runner.py` — CLI demo (no UI). Run with `python -m src.demo_runner`.

## UI: Streamlit Dashboard

Run the interactive dashboard:
```bash
streamlit run src/ui/dashboard.py
```

**Demo workflow:**
1. Select a transcript file and alert config in the sidebar.
2. Click **▶️ Start** — the transcript replays chunk by chunk in real time.
3. Alerts appear in the middle column as they fire, colour-coded by priority (🔴 red / 🟡 yellow / 🔵 info).
4. Click **▶** next to any alert to expand its full detail (trigger text, context before/after, LLM explanation) in the right column.
5. Use **⏹️ Stop** to pause and **🔄 Reset** to clear all state.

## Conventions

- English for all code and comments.
- All inter-module data must use the Pydantic models defined in `src/models/schemas.py` — do not pass raw dicts between layers.
- `stream_id` format: `{TICKER}_{QUARTER}_{YEAR}` (e.g., `AAPL_Q1_2025`). Use `"*"` in `AlertRule.stream_id` to match all streams.
- `AlertRule.priority` values: `"red"` | `"yellow"` | `"info"`.
- `AlertRule.rule_type` values: `"keyword"` | `"speaker_change"` | `"numeric_threshold"` | `"topic"` | `"sentiment_shift"`.
- `trigger_layer` in `AlertOutput` indicates which layer fired: `0`, `1`, or `2`.
