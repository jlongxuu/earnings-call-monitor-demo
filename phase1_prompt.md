# Phase 1: Project Setup & Data Contracts

## Project Context

This is a **real-time multi-stream earnings call monitoring tool** for fundamental equity analysts at hedge funds. The system monitors multiple earnings calls simultaneously, detects important events using a 3-layer detection pipeline (Layer 0: structural/regex, Layer 1: keyword+sentiment NLP, Layer 2: LLM deep analysis), and sends personalized alerts based on analyst-defined rules.

## Task

Set up the project structure and create the core data contract files. These schemas are the foundation — every module in the system will consume these formats.

### 1. Create project structure:

```
earnings-call-monitor/
├── CLAUDE.md              (already exists)
├── README.md
├── requirements.txt
├── config/
│   └── example_alert_rules.json
├── src/
│   ├── __init__.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── schemas.py        # All data contracts here
│   ├── layer0/
│   │   ├── __init__.py
│   │   └── structural.py     # Placeholder
│   ├── layer1/
│   │   ├── __init__.py
│   │   └── keyword_sentiment.py  # Placeholder
│   ├── layer2/
│   │   ├── __init__.py
│   │   └── llm_analysis.py   # Placeholder
│   ├── pipeline/
│   │   ├── __init__.py
│   │   └── alert_manager.py  # Placeholder
│   ├── simulator/
│   │   ├── __init__.py
│   │   └── transcript_replay.py  # Placeholder
│   └── ui/
│       ├── __init__.py
│       └── dashboard.py      # Placeholder
└── tests/
    └── __init__.py
```

### 2. In `src/models/schemas.py`, define these Pydantic models:

#### TranscriptChunk
The atomic unit of data flowing through the pipeline. Every module reads this format.

Fields:
- `stream_id: str` — identifies which earnings call this belongs to (e.g., "AAPL_Q1_2025")
- `chunk_index: int` — sequential index of this chunk in the stream
- `timestamp: datetime` — when this chunk was spoken/received
- `speaker_name: str` — who is speaking (e.g., "Tim Cook", "Operator")
- `speaker_role: Optional[str]` — role if known (e.g., "CEO", "CFO", "Analyst", "Operator")
- `text: str` — the actual transcript text
- `is_qa_section: bool = False` — whether we're in the Q&A portion of the call

#### AlertRule
How an analyst defines what they care about for a given call. This is the customization layer.

Fields:
- `rule_id: str` — unique identifier
- `rule_name: str` — human-readable name (e.g., "Revenue guidance alert")
- `stream_id: str` — which call this rule applies to ("*" for all streams)
- `priority: str` — "red" | "yellow" | "info"
- `rule_type: str` — "keyword" | "speaker_change" | "numeric_threshold" | "topic" | "sentiment_shift"
- `keywords: Optional[List[str]]` — for keyword-type rules (e.g., ["guidance", "outlook", "raised"])
- `speaker_filter: Optional[List[str]]` — only trigger when these speakers are talking (e.g., ["CEO", "CFO"])
- `numeric_patterns: Optional[List[str]]` — regex patterns for numbers (e.g., [r"\d+\.?\d*%", r"\$\d+"])
- `topic_description: Optional[str]` — natural language description for LLM layer (e.g., "management expressing uncertainty about China market")
- `sentiment_threshold: Optional[float]` — trigger when sentiment score drops below this value
- `enabled: bool = True`

#### AlertOutput
What gets produced when a detection fires. The UI and notification system consume this.

Fields:
- `alert_id: str` — unique identifier (use uuid)
- `timestamp: datetime` — when the alert was generated
- `stream_id: str` — which call triggered it
- `priority: str` — "red" | "yellow" | "info"
- `trigger_layer: int` — which layer detected it (0, 1, or 2)
- `trigger_rule_id: str` — which rule was matched
- `trigger_rule_name: str` — human-readable rule name
- `headline: str` — short summary of what triggered (e.g., "CFO mentioned revenue miss")
- `trigger_text: str` — the specific text that triggered the alert
- `context_before: List[str]` — previous N chunks of text for context
- `context_after: List[str]` — subsequent chunks (filled in after the fact)
- `speaker_name: str`
- `speaker_role: Optional[str]`
- `metadata: dict` — flexible field for layer-specific data (e.g., sentiment score, matched keywords, LLM reasoning)

#### MonitorConfig
Top-level configuration for monitoring a specific earnings call.

Fields:
- `stream_id: str` — unique identifier for this stream
- `company_name: str` — e.g., "Apple Inc."
- `ticker: str` — e.g., "AAPL"
- `event_type: str` — "earnings_call" | "investor_day" | "conference"
- `alert_rules: List[AlertRule]` — all rules for this stream
- `context_window_size: int = 5` — how many chunks before/after to capture for alerts
- `created_at: datetime`

### 3. In `config/example_alert_rules.json`, create a realistic example:

Create a sample MonitorConfig for an Apple earnings call with 5-6 diverse alert rules covering:
- A red-priority keyword rule for revenue guidance language
- A yellow-priority speaker change rule (alert when CFO starts speaking)
- A red-priority numeric threshold rule for margin percentages
- A yellow-priority topic rule for China/geopolitical risk (for LLM layer)
- An info-priority sentiment shift rule
- A yellow-priority keyword rule for competitive mentions (e.g., "Samsung", "Google", "AI")

### 4. In `requirements.txt`, include:
```
pydantic>=2.0
```
(We'll add more dependencies as we build each layer)

### 5. Update `CLAUDE.md` with:
- Project description: Real-time multi-stream earnings call monitoring tool with personalized alerting for hedge fund analysts
- Tech stack: Python 3.11+, Pydantic for data models
- Architecture: 3-layer detection pipeline (Layer 0: structural/regex, Layer 1: keyword+sentiment, Layer 2: LLM)
- Key file locations: schemas in src/models/, detection layers in src/layer0-2/
- Convention: English for all code and comments

### 6. Create placeholder files:
For all the placeholder .py files in layer0/, layer1/, layer2/, pipeline/, simulator/, ui/ — just add a docstring explaining what the module will do. Don't implement anything yet.

After creating all files, run: `git add -A && git commit -m "Phase 1: project scaffolding and data contracts"`
