# Phase 7: Streamlit Dashboard UI

Before starting, press Shift+Tab to enable auto-accept mode.

## Context

The entire backend pipeline is complete. Now we build the analyst-facing UI. We're using Streamlit because it's the fastest way to build a data-driven dashboard in Python, and you already have it in your toolkit.

The dashboard simulates real-time monitoring of earnings calls. It shows:
1. Live transcript feed (new chunks appear as they arrive)
2. Alert feed with color-coded priority levels
3. Alert detail panel (click an alert to see context and LLM analysis)
4. Pipeline statistics

For the demo, we use the transcript simulator to replay saved transcripts.

## Task 1: Install Streamlit

Update `requirements.txt` — add:
```
streamlit>=1.30
```

Then run: `pip install streamlit`

## Task 2: Create the dashboard

Create `src/ui/dashboard.py`:

```python
"""
Earnings Call Monitor — Streamlit Dashboard

Real-time monitoring dashboard for earnings call alerts.
Displays transcript feed, alert notifications, and pipeline statistics.

Run with: streamlit run src/ui/dashboard.py
"""
```

### Page config and layout:

```python
import streamlit as st

st.set_page_config(
    page_title="Earnings Call Monitor",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)
```

### Sidebar — Configuration:

```python
with st.sidebar:
    st.title("📡 Earnings Call Monitor")
    st.markdown("---")
    
    st.subheader("Stream Configuration")
    # Transcript file selector — scan data/sample_transcripts/ for available files
    # Stream ID input (auto-derived from filename)
    
    st.subheader("Pipeline Settings")
    # Checkbox: Use Mock LLM (default True)
    # Slider: Replay speed (0.5s - 5.0s delay between chunks, default 1.0s)
    # Slider: Context window size (1-10, default 5)
    
    st.subheader("Alert Filter")
    # Multi-select: Priority levels to show (red, yellow, info — default all)
    # Multi-select: Layers to show (0, 1, 2 — default all)
    
    st.markdown("---")
    # Start/Stop monitoring button
    # Reset button (clear all state)
```

### Main area — Three-column layout:

```python
col_transcript, col_alerts, col_detail = st.columns([2, 1.5, 1.5])
```

#### Left column: Transcript Feed

```python
with col_transcript:
    st.subheader("📝 Live Transcript")
    # Show a scrollable container with transcript chunks
    # Each chunk shows: [timestamp] Speaker (Role): text
    # Chunks that triggered alerts should be highlighted:
    #   - Red alert chunks: light red background
    #   - Yellow alert chunks: light yellow background
    #   - Escalated chunks: small "🔺 Escalated to LLM" badge
    # New chunks appear at the bottom (most recent last)
    # Auto-scroll to bottom
```

Use `st.container()` with fixed height for the transcript area. For highlighting, use st.markdown with custom HTML/CSS:

```python
def format_chunk(chunk, alerts_for_chunk, escalated):
    """Format a single transcript chunk with optional alert highlighting."""
    timestamp_str = chunk.timestamp.strftime("%H:%M:%S")
    speaker = f"**{chunk.speaker_name}**"
    if chunk.speaker_role:
        speaker += f" ({chunk.speaker_role})"
    
    # Determine background color based on alerts
    if any(a.priority == "red" for a in alerts_for_chunk):
        bg_color = "#ffcccc"  # light red
    elif any(a.priority == "yellow" for a in alerts_for_chunk):
        bg_color = "#fff3cd"  # light yellow
    else:
        bg_color = "transparent"
    
    escalation_badge = " 🔺" if escalated else ""
    
    html = f"""
    <div style="background-color: {bg_color}; padding: 8px; margin: 4px 0; border-radius: 4px; border-left: 3px solid {'#dc3545' if bg_color == '#ffcccc' else '#ffc107' if bg_color == '#fff3cd' else '#dee2e6'};">
        <small style="color: #666;">[{timestamp_str}]</small> {speaker}{escalation_badge}<br/>
        <span style="font-size: 0.95em;">{chunk.text}</span>
    </div>
    """
    return html
```

#### Middle column: Alert Feed

```python
with col_alerts:
    st.subheader("🚨 Alert Feed")
    # Show alerts in reverse chronological order (newest first)
    # Each alert card shows:
    #   - Priority badge (🔴 red, 🟡 yellow, 🔵 info)
    #   - Headline
    #   - Speaker name
    #   - Layer badge (L0/L1/L2)
    #   - Timestamp
    # Clicking/selecting an alert shows details in the right column
```

Alert card formatting:

```python
def format_alert_card(alert, index):
    """Format an alert as a clickable card."""
    priority_emoji = {"red": "🔴", "yellow": "🟡", "info": "🔵"}
    layer_label = f"L{alert.trigger_layer}"
    
    html = f"""
    <div style="background-color: {'#f8d7da' if alert.priority == 'red' else '#fff3cd' if alert.priority == 'yellow' else '#d1ecf1'}; 
                padding: 10px; margin: 6px 0; border-radius: 6px; cursor: pointer;">
        <div style="display: flex; justify-content: space-between; align-items: center;">
            <span>{priority_emoji.get(alert.priority, '⚪')} <strong>{alert.headline}</strong></span>
            <span style="font-size: 0.8em; background: #333; color: white; padding: 2px 6px; border-radius: 3px;">{layer_label}</span>
        </div>
        <small style="color: #666;">{alert.speaker_name} · {alert.timestamp.strftime("%H:%M:%S")} · {alert.trigger_rule_name}</small>
    </div>
    """
    return html
```

Use `st.radio` or `st.selectbox` hidden behind the cards to make alerts selectable, or use streamlit's `st.button` per alert card.

#### Right column: Alert Detail

```python
with col_detail:
    st.subheader("📋 Alert Detail")
    # When an alert is selected from the feed:
    # Show full details:
    #   - Priority + Layer + Rule name
    #   - Headline
    #   - Trigger text (the actual quote)
    #   - Context before (previous chunks, dimmed)
    #   - Context after (subsequent chunks, dimmed)
    #   - Metadata (matched keywords, sentiment score, LLM explanation if Layer 2)
    # When no alert is selected:
    #   - Show a placeholder message
```

### Bottom area: Statistics bar

```python
st.markdown("---")
stat_cols = st.columns(6)
with stat_cols[0]:
    st.metric("Chunks Processed", total_chunks)
with stat_cols[1]:
    st.metric("Total Alerts", total_alerts)
with stat_cols[2]:
    st.metric("🔴 Red", red_count)
with stat_cols[3]:
    st.metric("🟡 Yellow", yellow_count)
with stat_cols[4]:
    st.metric("🔵 Info", info_count)
with stat_cols[5]:
    st.metric("Escalated to LLM", escalated_count)
```

### Real-time simulation logic:

Use Streamlit's session state + `st.rerun()` pattern for simulated real-time updates:

```python
# In session state:
# st.session_state.chunks_processed: List of processed chunks
# st.session_state.all_alerts: List of all alerts
# st.session_state.pipeline: PipelineOrchestrator instance
# st.session_state.transcript_chunks: All loaded chunks
# st.session_state.current_index: Current chunk index
# st.session_state.is_running: Whether simulation is active
# st.session_state.selected_alert_index: Which alert is selected for detail view

def initialize_session():
    """Initialize or reset session state."""
    if "pipeline" not in st.session_state:
        st.session_state.chunks_processed = []
        st.session_state.all_alerts = []
        st.session_state.current_index = 0
        st.session_state.is_running = False
        st.session_state.selected_alert_index = None
        # Don't create pipeline yet — wait for user to click Start

def process_next_chunk():
    """Process the next chunk in the transcript."""
    if st.session_state.current_index >= len(st.session_state.transcript_chunks):
        st.session_state.is_running = False
        return
    
    chunk = st.session_state.transcript_chunks[st.session_state.current_index]
    prev_chunk = (st.session_state.transcript_chunks[st.session_state.current_index - 1] 
                  if st.session_state.current_index > 0 else None)
    
    result = st.session_state.pipeline.process_chunk(chunk, prev_chunk)
    st.session_state.chunks_processed.append(result)
    st.session_state.all_alerts.extend(result["new_alerts"])
    st.session_state.current_index += 1

# In the main flow, after rendering:
if st.session_state.is_running:
    process_next_chunk()
    time.sleep(delay_seconds)
    st.rerun()
```

### Start/Stop button logic:

```python
col_start, col_stop, col_reset = st.sidebar.columns(3)
with col_start:
    if st.button("▶️ Start", disabled=st.session_state.is_running):
        # Load transcript, create pipeline, set is_running = True
        st.session_state.is_running = True
        st.rerun()
with col_stop:
    if st.button("⏹️ Stop", disabled=not st.session_state.is_running):
        st.session_state.is_running = False
with col_reset:
    if st.button("🔄 Reset"):
        # Clear all session state
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()
```

## Task 3: Add custom CSS

At the top of the dashboard, add custom CSS for better visual styling:

```python
st.markdown("""
<style>
    /* Make the transcript area scrollable */
    .transcript-container {
        max-height: 600px;
        overflow-y: auto;
        padding: 10px;
    }
    
    /* Alert cards hover effect */
    .alert-card:hover {
        opacity: 0.85;
        transform: translateY(-1px);
        transition: all 0.2s;
    }
    
    /* Stats bar styling */
    .stMetric {
        background-color: #f8f9fa;
        padding: 10px;
        border-radius: 8px;
    }
    
    /* Reduce padding for denser layout */
    .block-container {
        padding-top: 1rem;
        padding-bottom: 0rem;
    }
    
    /* Section divider styling */
    hr {
        margin: 0.5rem 0;
    }
</style>
""", unsafe_allow_html=True)
```

## Task 4: Test the dashboard

No pytest for UI — just make sure it runs without errors:

```bash
streamlit run src/ui/dashboard.py
```

It should:
1. Open in browser
2. Show the sidebar with config options
3. When "Start" is clicked, begin processing chunks one by one
4. Transcript appears on the left, alerts on the middle
5. Clicking an alert shows detail on the right
6. Stats update at the bottom
7. Stop and Reset buttons work

## Task 5: Update CLAUDE.md

Add:
- UI: Streamlit dashboard, run with `streamlit run src/ui/dashboard.py`
- Demo workflow: Start → watch transcript replay → alerts appear in real-time → click alerts for details

## Task 6: Git commit and push

```bash
git add -A && git commit -m "Phase 7: Streamlit dashboard UI with real-time simulation"
git push
```
