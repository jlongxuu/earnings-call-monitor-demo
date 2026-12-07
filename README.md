# Earnings Call Monitor

Earnings Call Monitor helps fundamental equity analysts and discretionary traders at hedge funds follow several earnings calls at once.

During earnings season, two or more companies in the same industry can hold calls at the same time (happened a lot during my last internship!). While the analyst is listening to one management team, the other might cut its revenue forecast or explain why margins are falling. The analyst needs to catch that comment while there's still time to hear the follow-up questions.

A systematic strategy can trade automatically when a predefined signal fires. For a discretionary trader, the edge comes from judging what management's comments mean for the business and what the market has already priced in. A company can cut its forecast and still see its stock rise if investors were expecting a bigger cut.

Earnings Call Monitor automates the transcript monitoring. It flags passages using rules analysts set for each company and takes them straight to the quote. The decision to trade stays with the trader.

## Demo

Switch between Apple, Microsoft and NVIDIA earnings calls while they replay in parallel. Click an alert to jump to the line that triggered it.

![Switching between three earnings call transcripts](demo/earnings-call-monitor.gif)

[Download the 24-second demo (MP4)](https://github.com/jlongxuu/earnings-call-monitor-demo/raw/refs/heads/main/demo/earnings-call-monitor.mp4)

## What it does

- Monitors multiple earnings calls simultaneously by ingesting live transcript streams.
- Detects important events through a 3-layer pipeline:
  - **Layer 0** — Structural/regex: speaker changes, numeric thresholds, keyword matching (fast, deterministic)
  - **Layer 1** — Keyword + sentiment NLP: contextual keyword scoring, sentiment shift detection
  - **Layer 2** — LLM deep analysis: topic-level understanding via natural language rule descriptions
- Sends personalized, priority-coded alerts based on analyst-defined rules.

## Quickstart

```bash
pip install -r requirements.txt
```

## Configuration

Copy `config/example_alert_rules.json` and customize the `AlertRule` entries for the company and events the analyst wants to track. Load the config as a `MonitorConfig` via `src/models/schemas.py`.

## Project structure

```
src/models/          # Data contracts (TranscriptChunk, AlertRule, AlertOutput, MonitorConfig)
src/layer0/          # Structural / regex detection
src/layer1/          # Keyword + sentiment NLP
src/layer2/          # LLM deep analysis
src/pipeline/        # Orchestration and alert routing
src/simulator/       # Transcript replay for local development
src/ui/              # Dashboard
config/              # Example alert rule configurations
tests/               # Test suite
```
