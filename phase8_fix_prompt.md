# Phase 8 UI Refinement

Before starting, press Shift+Tab to enable auto-accept mode.

## Changes to make in `src/ui/dashboard.py`:

### Change 1: Transcript tabs show only their own stream

Currently the transcript content in each tab seems to mix streams. Fix so that each tab (AAPL / MICROSOFT / NVIDIA) shows ONLY that stream's chunks. Each tab should have its own independent scrollable transcript box showing only chunks where `chunk.stream_id` matches that tab's stream.

### Change 2: Clicking an alert card directly selects it AND switches transcript tab

Remove the small ▶ button next to each alert card. Instead, make the ENTIRE alert card clickable (use st.button with the full card content, or a similar approach).

When an alert card is clicked:
1. Set that alert as the selected alert (show its detail in the right column)
2. Automatically switch the transcript tab to the stream that alert belongs to (so if you click an NVIDIA alert, the left transcript panel switches to the NVIDIA tab)

To switch tabs programmatically, you may need to track the active tab in session state and use `st.tabs()` with a key, or use `st.radio` as a tab-like selector instead of `st.tabs()` since `st.tabs` doesn't support programmatic switching easily. If `st.tabs` doesn't support programmatic control, replace it with:

```python
# Use radio buttons styled as tabs for the transcript selector
active_stream = st.radio(
    "Stream",
    options=[config["stream_id"] for config in active_streams],
    horizontal=True,
    key="active_transcript_tab",
    label_visibility="collapsed"
)
# Then only render the transcript for active_stream
```

When an alert is clicked, set `st.session_state.active_transcript_tab` to that alert's stream_id, which will automatically switch the transcript view.

### Change 3: Make Alert Detail scrollable

Wrap the entire Alert Detail column content in a scrollable container with fixed max-height (550px, same as transcript), so long detail content (context before + trigger text + context after + metadata) scrolls within its box instead of stretching the page.

### Summary of the new interaction flow:

1. Analyst watches unified Alert Feed (middle column) — alerts from all streams appear here
2. Analyst clicks an alert card directly (no small arrow button)
3. Left column: transcript automatically switches to that alert's stream
4. Right column: alert detail appears with full context, scrollable
5. Analyst reads the context, decides whether to act

This is a much more natural workflow for the analyst.

After changes, test with 3 streams running simultaneously. Verify:
- Each transcript tab shows only its own stream's content
- Clicking an NVIDIA alert switches transcript to NVIDIA tab and shows alert detail
- Alert detail is scrollable when content is long

Then: `git add -A && git commit -m "Phase 8: UI refinement - clickable alerts, tab sync, scrollable detail" && git push`
