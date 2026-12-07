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

- Replays up to three saved earnings call transcripts in parallel with a shared alert feed.
- Detects important events through a 3-layer pipeline:
  - **Layer 0** — Structural/regex: speaker changes, numeric thresholds, keyword matching (fast, deterministic)
  - **Layer 1** — Keyword + sentiment NLP: contextual keyword scoring, sentiment shift detection
  - **Layer 2** — LLM deep analysis: topic-level understanding via natural language rule descriptions
- Sends personalized, priority-coded alerts based on analyst-defined rules.

## Quickstart

Run the dashboard from the repository root.

```bash
python -m pip install -r requirements.txt
python -m streamlit run src/ui/dashboard.py
```

Open the local URL printed in the terminal. Set **Number of streams** to **3**, leave **Use Mock LLM** enabled, and click **Start** to replay the Apple, Microsoft, and NVIDIA samples. The demo runs without an API key.

For a terminal-only run through the Apple sample, use `python -m src.demo_runner`.

## Configuration

Each call has an alert config selected in the dashboard. The [Apple config](config/example_alert_rules.json) shows how to set rules for events such as guidance changes, margin figures, and competitor mentions. To add a config, copy it in `config/` and edit the `alert_rules` list. Give each parallel call a unique `stream_id` and update any rules scoped to that ID.

## Connecting live calls

The dashboard currently starts from saved transcript files. Live monitoring would need either a live transcript feed or a way to capture the webcast audio and pass it to a streaming speech-to-text service. In either case, an adapter would turn the incoming text into [`TranscriptChunk`](src/models/schemas.py) objects with the call ID, timestamp, and speaker label, and feed them into the alert pipeline as they arrive. This integration is a next step.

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
data/sample_transcripts/  # Simulated calls for local replay
tests/               # Test suite
```
