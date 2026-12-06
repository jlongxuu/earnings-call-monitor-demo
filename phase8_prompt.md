# Phase 8: Multi-Stream Monitoring

Before starting, press Shift+Tab to enable auto-accept mode.

## Context

This is the core differentiator of the product — monitoring multiple earnings calls simultaneously. An analyst following Apple, Microsoft, and NVIDIA earnings happening at the same time should see all three streams in one dashboard with a unified alert feed.

## Task 1: Create additional sample transcripts

Create two more simulated transcripts in `data/sample_transcripts/`:

### `microsoft_q2_2025_simulated.json` (~50 turns)
Structure: opening → CEO (Satya Nadella) prepared remarks → CFO (Amy Hood) prepared remarks → Q&A → closing.
Content themes:
- Azure cloud revenue growth, AI services (Copilot) adoption
- Gaming division (Xbox/Activision) performance
- Include numbers: cloud revenue $35.1B, Azure grew 29%, operating margin 44.2%
- Q&A: question about AI capex spending, question about competition with AWS/Google Cloud
- One evasive answer about regulatory concerns in EU
- Mention of layoffs/restructuring

### `nvidia_q4_2025_simulated.json` (~50 turns)
Structure: opening → CEO (Jensen Huang) prepared remarks → CFO (Colette Kress) prepared remarks → Q&A → closing.
Content themes:
- Data center GPU revenue, AI training demand
- Include numbers: data center revenue $30.8B, total revenue $39.3B, gross margin 73.5%
- New chip announcements (Blackwell), supply constraints
- Q&A: question about China export restrictions, question about customer concentration
- Strong bullish tone in prepared remarks, more cautious in Q&A about sustainability
- Mention of competition (AMD, custom chips from Google/Amazon)

### Create matching alert configs

Create `config/microsoft_alert_rules.json`:
- MonitorConfig for Microsoft (MSFT) with 4-5 rules:
  - Red keyword: ["Azure", "cloud revenue", "growth deceleration"]
  - Yellow keyword: ["Copilot", "AI", "adoption"]
  - Red numeric threshold for margin percentages
  - Yellow topic: "regulatory risk or antitrust concerns in Europe"
  - Info sentiment shift

Create `config/nvidia_alert_rules.json`:
- MonitorConfig for NVIDIA (NVDA) with 4-5 rules:
  - Red keyword: ["Blackwell", "supply", "demand", "data center"]
  - Yellow keyword: ["China", "export", "restriction"]
  - Red numeric threshold for revenue numbers
  - Yellow topic: "customer concentration risk or single-customer dependency"
  - Info sentiment shift

## Task 2: Extend the dashboard for multi-stream

Modify `src/ui/dashboard.py` to support multiple concurrent streams:

### Sidebar changes:

Replace the single transcript selector with a multi-stream configuration section:

```python
st.subheader("Stream Configuration")

# Number of streams (1-3)
num_streams = st.selectbox("Number of streams", [1, 2, 3], index=0)

# For each stream, show transcript + config selector
streams_config = []
for i in range(num_streams):
    st.markdown(f"**Stream {i+1}**")
    transcript_file = st.selectbox(f"Transcript", available_transcripts, key=f"transcript_{i}")
    config_file = st.selectbox(f"Alert config", available_configs, key=f"config_{i}")
    streams_config.append({"transcript": transcript_file, "config": config_file})
```

### Main area layout changes:

For multi-stream, reorganize the layout:

**Option A (recommended for 2-3 streams):**
- Top section: Tabbed transcript feeds (one tab per stream, each tab shows that stream's transcript)
- Middle section: Unified alert feed (all streams combined, color-coded by stream) — this is the key panel the analyst watches
- Bottom section: Alert detail (when an alert is selected)
- Stats bar at the very bottom

Use `st.tabs()` for the transcript feeds:
```python
if num_streams > 1:
    transcript_tabs = st.tabs([f"📝 {config['stream_id']}" for config in streams_config])
    for i, tab in enumerate(transcript_tabs):
        with tab:
            # render transcript for stream i
else:
    # single stream: use the current layout
```

### Unified Alert Feed:

The alert feed should show alerts from ALL streams, sorted by timestamp (newest first). Each alert card should include a **stream badge** showing which call it came from:

```python
def format_alert_card_multistream(alert):
    # Same as before, but add a stream badge:
    # e.g., "AAPL" in a small colored badge
    # Use different accent colors per stream for visual distinction:
    # Stream 1: blue accent
    # Stream 2: purple accent  
    # Stream 3: green accent
```

### Pipeline changes:

Create one `PipelineOrchestrator` per stream, each with its own alert rules and sentiment tracker. But feed all alerts into a single unified alert list for display.

```python
# In session state:
# st.session_state.pipelines: Dict[str, PipelineOrchestrator]  — one per stream
# st.session_state.stream_chunks: Dict[str, List]  — chunks per stream
# st.session_state.all_alerts: List  — unified alert feed
# st.session_state.stream_colors: Dict[str, str]  — color per stream

def process_next_chunks():
    """Process one chunk from each active stream."""
    for stream_id, pipeline in st.session_state.pipelines.items():
        # Get next chunk for this stream
        # Process through pipeline
        # Add new alerts to unified feed
    # Sort unified feed by timestamp
```

### Stream status indicators:

In the sidebar or top area, show the status of each stream:
```python
for stream_id in active_streams:
    col1, col2 = st.columns([3, 1])
    with col1:
        st.text(f"{ticker} — {company_name}")
    with col2:
        if stream_complete:
            st.success("Done")
        elif stream_active:
            st.info("Live")
```

## Task 3: Update stats bar for multi-stream

The bottom stats bar should show:
- Per-stream chunk counts
- Total alerts across all streams
- Red/Yellow/Info counts (all streams combined)
- A small breakdown by stream

## Task 4: Test multi-stream

No automated tests — manual testing:

1. Start with 1 stream (Apple) — verify existing functionality still works
2. Start with 2 streams (Apple + Microsoft) — verify both transcript tabs work, alerts from both streams appear in unified feed with stream badges
3. Start with 3 streams (Apple + Microsoft + NVIDIA) — verify all three work

## Task 5: Git commit and push

```bash
git add -A && git commit -m "Phase 8: Multi-stream monitoring with unified alert feed"
git push
```
