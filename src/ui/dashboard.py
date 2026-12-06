"""
Earnings Call Monitor — Streamlit Dashboard

Real-time monitoring dashboard for earnings call alerts.
Supports 1-3 simultaneous transcript streams with a unified alert feed.

Run with: streamlit run src/ui/dashboard.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

# Ensure project root is on sys.path so `src.*` imports work when launched via
# `streamlit run src/ui/dashboard.py` from any working directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import streamlit as st
import streamlit.components.v1 as components

# ---------------------------------------------------------------------------
# Page config — must be first Streamlit call
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Earnings Call Monitor",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .block-container {
        padding-top: 2.5rem;
        padding-bottom: 0rem;
    }
    hr {
        margin: 0.5rem 0;
    }
    /* Make alert-feed buttons left-aligned and multi-line */
    div[data-testid="stVerticalBlockBorderWrapper"] .stButton > button,
    .stButton > button {
        text-align: left !important;
        white-space: pre-line !important;
        line-height: 1.45 !important;
    }
    @keyframes highlight-pulse {
        0%   { box-shadow: 0 0 20px rgba(255,193,7,0.8); background-color: rgba(255,193,7,0.35); }
        50%  { box-shadow: 0 0 10px rgba(255,193,7,0.4); background-color: rgba(255,193,7,0.18); }
        100% { box-shadow: none; }
    }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).parent.parent.parent
_TRANSCRIPTS_DIR = _PROJECT_ROOT / "data" / "sample_transcripts"
_CONFIG_DIR = _PROJECT_ROOT / "config"

# Per-stream accent colours for badges / tints
_STREAM_COLORS = [
    {"badge_bg": "rgba(0,102,204,0.75)",  "tint": "rgba(0,102,204,0.08)"},   # blue
    {"badge_bg": "rgba(128,0,200,0.75)",  "tint": "rgba(128,0,200,0.08)"},   # purple
    {"badge_bg": "rgba(0,160,80,0.75)",   "tint": "rgba(0,160,80,0.08)"},    # green
]



_TRANSCRIPT_FEED_STYLE = (
    "height:{height}px;overflow-y:auto;"
    "border:1px solid rgba(128,128,128,0.25);border-radius:0.5rem;padding:0.75rem;"
)


def _scan_transcripts() -> List[Path]:
    if _TRANSCRIPTS_DIR.exists():
        return sorted(_TRANSCRIPTS_DIR.glob("*.json"))
    return []


def _scan_configs() -> List[Path]:
    if _CONFIG_DIR.exists():
        return sorted(_CONFIG_DIR.glob("*.json"))
    return []


def _load_monitor_config(config_path: Path):
    from src.models.schemas import MonitorConfig
    with config_path.open() as f:
        data = json.load(f)
    return MonitorConfig(**data)


def _ticker_from_stream_id(stream_id: str) -> str:
    return stream_id.split("_")[0]


# ---------------------------------------------------------------------------
# HTML helpers
# ---------------------------------------------------------------------------

def format_chunk(chunk, alerts_for_chunk, escalated: bool, highlight: bool = False) -> str:
    timestamp_str = chunk.timestamp.strftime("%H:%M:%S")
    speaker = f"<strong>{chunk.speaker_name}</strong>"
    if chunk.speaker_role:
        speaker += f" ({chunk.speaker_role})"

    if any(a.priority == "red" for a in alerts_for_chunk):
        bg_color = "rgba(220,53,69,0.15)"
        border_color = "rgba(220,53,69,0.5)"
    elif any(a.priority == "yellow" for a in alerts_for_chunk):
        bg_color = "rgba(255,193,7,0.15)"
        border_color = "rgba(255,193,7,0.5)"
    else:
        bg_color = "rgba(128,128,128,0.05)"
        border_color = "rgba(128,128,128,0.2)"

    escalation_badge = " 🔺" if escalated else ""
    text_escaped = chunk.text.replace("<", "&lt;").replace(">", "&gt;")
    anchor_id = f"chunk-{chunk.stream_id}-{chunk.chunk_index}"
    highlight_style = "animation:highlight-pulse 2s ease-in-out;" if highlight else ""

    return (
        f'<div id="{anchor_id}" style="background-color:{bg_color};padding:8px;margin:4px 0;'
        f'border-radius:4px;border-left:3px solid {border_color};color:inherit;{highlight_style}">'
        f'<small style="opacity:0.6;">[{timestamp_str}]</small> {speaker}{escalation_badge}<br/>'
        f'<span style="font-size:0.95em;">{text_escaped}</span></div>'
    )


def format_alert_card(alert, selected: bool = False,
                      stream_color: Optional[dict] = None) -> str:
    priority_emoji = {"red": "🔴", "yellow": "🟡", "info": "🔵"}
    layer_label = f"L{alert.trigger_layer}"

    if alert.priority == "red":
        bg = "rgba(220,53,69,0.15)"
        sel_border = "2px solid rgba(220,53,69,0.8)"
    elif alert.priority == "yellow":
        bg = "rgba(255,193,7,0.15)"
        sel_border = "2px solid rgba(255,193,7,0.8)"
    else:
        bg = "rgba(13,202,240,0.15)"
        sel_border = "2px solid rgba(13,202,240,0.8)"

    border = sel_border if selected else "2px solid transparent"
    headline_escaped = alert.headline.replace("<", "&lt;").replace(">", "&gt;")

    stream_badge = ""
    if stream_color:
        ticker = _ticker_from_stream_id(alert.stream_id)
        stream_badge = (
            f'<span style="font-size:0.72em;background:{stream_color["badge_bg"]};'
            f'color:white;padding:1px 5px;border-radius:3px;margin-right:4px;">'
            f'{ticker}</span>'
        )

    return (
        f'<div class="alert-card" style="background-color:{bg};padding:10px;margin:6px 0;'
        f'border-radius:6px;cursor:pointer;border:{border};color:inherit;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span>{stream_badge}{priority_emoji.get(alert.priority,"⚪")} '
        f'<strong>{headline_escaped}</strong></span>'
        f'<span style="font-size:0.8em;background:rgba(0,0,0,0.55);color:white;'
        f'padding:2px 6px;border-radius:3px;">{layer_label}</span></div>'
        f'<small style="opacity:0.65;">'
        f'{alert.speaker_name} · {alert.timestamp.strftime("%H:%M:%S")} · {alert.trigger_rule_name}'
        f'</small></div>'
    )


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

def initialize_session():
    defaults: dict = {
        "pipelines": {},           # stream_id -> PipelineOrchestrator
        "stream_chunks": {},       # stream_id -> List[TranscriptChunk]
        "stream_indices": {},      # stream_id -> int
        "stream_results": {},      # stream_id -> List[result dict]
        "stream_alert_maps": {},   # stream_id -> {chunk_index: [alerts]}
        "stream_escalated": {},    # stream_id -> set
        "stream_color_map": {},    # stream_id -> color dict
        "all_alerts": [],
        "is_running": False,
        "selected_alert_index": None,
        "active_transcript_tab": None,  # stream_id of the currently visible transcript
        "scroll_to_chunk": None,        # (stream_id, chunk_index) set on alert click
        "generated_rules": [],          # rules from Quick Rule Creator, awaiting review
        "pending_rules": [],            # approved rules to inject on next Start
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def reset_session():
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def start_monitoring(stream_configs: List[dict], use_mock: bool, context_window: int):
    from src.pipeline.orchestrator import PipelineOrchestrator
    from src.simulator.transcript_replay import load_transcript

    st.session_state.pipelines = {}
    st.session_state.stream_chunks = {}
    st.session_state.stream_indices = {}
    st.session_state.stream_results = {}
    st.session_state.stream_alert_maps = {}
    st.session_state.stream_escalated = {}
    st.session_state.stream_color_map = {}
    st.session_state.all_alerts = []
    st.session_state.selected_alert_index = None

    for i, cfg in enumerate(stream_configs):
        mc = cfg["monitor_config"]
        stream_id = mc.stream_id
        chunks = load_transcript(cfg["transcript_path"], stream_id=stream_id)
        pipeline = PipelineOrchestrator(
            alert_rules=mc.alert_rules,
            use_mock_llm=use_mock,
            context_window_size=context_window,
        )
        st.session_state.stream_chunks[stream_id] = chunks
        st.session_state.pipelines[stream_id] = pipeline
        st.session_state.stream_indices[stream_id] = 0
        st.session_state.stream_results[stream_id] = []
        st.session_state.stream_alert_maps[stream_id] = {}
        st.session_state.stream_escalated[stream_id] = set()
        st.session_state.stream_color_map[stream_id] = _STREAM_COLORS[i % len(_STREAM_COLORS)]

    # Add any pending rules from Quick Rule Creator
    pending = st.session_state.get("pending_rules", [])
    if pending:
        for stream_id, pipeline in st.session_state.pipelines.items():
            for rule in pending:
                rule_copy = rule.model_copy()
                rule_copy.stream_id = stream_id
                pipeline.alert_rules.append(rule_copy)
        st.session_state.pending_rules = []

    st.session_state.is_running = True


def process_next_chunks():
    """Advance each active stream by one chunk; merge alerts into unified feed."""
    any_active = False
    for stream_id, pipeline in st.session_state.pipelines.items():
        chunks = st.session_state.stream_chunks[stream_id]
        idx = st.session_state.stream_indices[stream_id]
        if idx >= len(chunks):
            continue
        any_active = True
        chunk = chunks[idx]
        prev_chunk = chunks[idx - 1] if idx > 0 else None
        result = pipeline.process_chunk(chunk, prev_chunk)
        st.session_state.stream_results[stream_id].append(result)
        new_alerts = result["new_alerts"]
        for a in new_alerts:
            if a.metadata is None:
                a.metadata = {}
            a.metadata["_chunk_index"] = chunk.chunk_index
        st.session_state.all_alerts.extend(new_alerts)
        if result["escalated"]:
            st.session_state.stream_escalated[stream_id].add(idx)
        st.session_state.stream_alert_maps[stream_id][chunk.chunk_index] = new_alerts
        st.session_state.stream_indices[stream_id] += 1

    if not any_active:
        st.session_state.is_running = False

    st.session_state.all_alerts.sort(key=lambda a: a.timestamp)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

initialize_session()

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("📡 Earnings Call Monitor")
    st.markdown("---")
    st.subheader("Stream Configuration")

    transcript_files = _scan_transcripts()
    config_files = _scan_configs()
    transcript_names = [f.name for f in transcript_files]
    config_names = [f.name for f in config_files]

    num_streams = st.selectbox("Number of streams", [1, 2, 3], index=0)

    streams_config_ui: List[dict] = []
    for i in range(num_streams):
        st.markdown(f"**Stream {i + 1}**")
        default_t = min(i, len(transcript_names) - 1) if transcript_names else 0
        default_c = min(i, len(config_names) - 1) if config_names else 0
        t_name = st.selectbox(
            "Transcript", transcript_names, index=default_t, key=f"transcript_{i}"
        ) if transcript_names else None
        c_name = st.selectbox(
            "Alert config", config_names, index=default_c, key=f"config_{i}"
        ) if config_names else None
        if t_name and c_name:
            streams_config_ui.append({
                "transcript_path": _TRANSCRIPTS_DIR / t_name,
                "config_path": _CONFIG_DIR / c_name,
            })

    loaded_configs: List = []
    for cfg_ui in streams_config_ui:
        try:
            mc = _load_monitor_config(cfg_ui["config_path"])
            loaded_configs.append(mc)
            st.caption(f"✓ {mc.ticker}: {len(mc.alert_rules)} rules")
        except Exception as e:
            st.error(f"Config error: {e}")
            loaded_configs.append(None)

    st.markdown("---")
    st.subheader("Pipeline Settings")

    use_mock_llm = st.checkbox("Use Mock LLM", value=True,
                               key="use_mock_llm_checkbox",
                               help="Uncheck to use real API (requires API key)")
    delay_seconds = st.slider("Replay speed (s/tick)", 0.1, 5.0, 0.3, 0.1)
    context_window = st.slider("Context window size", 1, 10, 5)

    st.markdown("---")
    st.subheader("Alert Filter")

    priority_filter = st.multiselect(
        "Priority levels", options=["red", "yellow", "info"],
        default=["red", "yellow", "info"],
    )
    layer_filter = st.multiselect(
        "Layers", options=[0, 1, 2], default=[0, 1, 2],
    )

    st.markdown("---")
    with st.expander("✨ Quick Rule Creator", expanded=False):
        st.caption("Describe what you want to monitor in natural language. Supports Chinese, English, or mixed.")

        brief_input = st.text_area(
            "Analyst briefing",
            placeholder=(
                "e.g., 重点关注 macro / IT spending 的点评，看市场环境有没有变好。"
                "对 GenAI 的点评。如果有提到关键词就立刻和我讲一下。\n\n"
                "Street expects Q4 exit rate +15%, buyside consensus ~20% for 2025."
            ),
            height=150,
            key="brief_input",
        )
        brief_company = st.text_input("Company (optional)", placeholder="e.g., Accenture", key="brief_company")
        brief_ticker = st.text_input("Ticker (optional)", placeholder="e.g., ACN", key="brief_ticker")

        use_mock_for_rules = st.session_state.get("use_mock_llm_checkbox", True)

        if st.button("🔮 Generate Rules", disabled=not brief_input, use_container_width=True):
            from src.pipeline.rule_generator import generate_rules_from_brief, generate_rules_from_brief_mock
            with st.spinner("Analyzing briefing..."):
                if use_mock_for_rules:
                    rules = generate_rules_from_brief_mock(
                        brief_input,
                        company_name=brief_company,
                        ticker=brief_ticker,
                    )
                else:
                    rules = generate_rules_from_brief(
                        brief_input,
                        company_name=brief_company,
                        ticker=brief_ticker,
                    )
                st.session_state.generated_rules = rules
                # Clear stale priority widget state so selectbox index
                # reflects the freshly generated rule priorities
                for k in list(st.session_state.keys()):
                    if k.startswith("priority_"):
                        del st.session_state[k]

        if st.session_state.generated_rules:
            st.markdown("---")
            st.markdown("**Generated Rules:**")
            _priority_labels = {"red": "🔴 High Priority Alert", "yellow": "🟡 Watch Alert", "info": "🔵 FYI Alert"}
            _card_styles = {
                "red":    "background:rgba(220,53,69,0.1);border-left:3px solid rgba(220,53,69,0.7);",
                "yellow": "background:rgba(255,193,7,0.1);border-left:3px solid rgba(255,193,7,0.7);",
                "info":   "background:rgba(13,202,240,0.1);border-left:3px solid rgba(13,202,240,0.7);",
            }
            for i, rule in enumerate(st.session_state.generated_rules):
                priority = rule.priority
                card_style = _card_styles.get(priority, _card_styles["info"])
                header = _priority_labels.get(priority, "⚪ Alert")
                keywords = rule.keywords or []
                if len(keywords) > 5:
                    kw_text = ", ".join(keywords[:5]) + f" and {len(keywords) - 5} more related terms"
                else:
                    kw_text = ", ".join(keywords) if keywords else "—"
                speakers_line = ""
                if rule.speaker_filter:
                    speakers_line = f'<div style="font-size:0.82em;margin-top:4px;opacity:0.8;">Speakers: {", ".join(rule.speaker_filter)}</div>'
                ref_line = ""
                if rule.reference_context:
                    ref_escaped = rule.reference_context.replace("<", "&lt;").replace(">", "&gt;")
                    ref_line = f'<div style="font-size:0.82em;margin-top:6px;">📊 Your context: {ref_escaped}</div>'
                topic_escaped = (rule.topic_description or "").replace("<", "&lt;").replace(">", "&gt;")
                name_escaped = rule.rule_name.replace("<", "&lt;").replace(">", "&gt;")
                kw_escaped = kw_text.replace("<", "&lt;").replace(">", "&gt;")
                st.markdown(
                    f'<div style="{card_style}padding:10px;border-radius:4px;margin:6px 0;color:inherit;">'
                    f'<div style="font-size:0.8em;font-weight:600;opacity:0.75;">{header}</div>'
                    f'<div style="font-weight:600;margin:2px 0 6px;">{name_escaped}</div>'
                    f'<div style="font-size:0.9em;">{topic_escaped}</div>'
                    f'<div style="font-size:0.82em;margin-top:6px;opacity:0.8;">Listening for: {kw_escaped}</div>'
                    f'{speakers_line}{ref_line}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                new_priority = st.selectbox(
                    "Override priority",
                    ["red", "yellow", "info"],
                    index=["red", "yellow", "info"].index(rule.priority),
                    key=f"priority_{i}",
                    label_visibility="collapsed",
                )
                rule.priority = new_priority

            col_add, col_discard = st.columns(2)
            with col_add:
                if st.button("✅ Add to Monitor", use_container_width=True):
                    if st.session_state.is_running or st.session_state.pipelines:
                        for stream_id, pipeline in st.session_state.pipelines.items():
                            for rule in st.session_state.generated_rules:
                                rule.stream_id = stream_id
                                rule.enabled = True
                                pipeline.alert_rules.append(rule)
                        st.success(f"Added {len(st.session_state.generated_rules)} rules to active monitoring!")
                    else:
                        if "pending_rules" not in st.session_state:
                            st.session_state.pending_rules = []
                        st.session_state.pending_rules.extend(st.session_state.generated_rules)
                        st.success(f"Saved {len(st.session_state.generated_rules)} rules. They'll be active when you start monitoring.")
                    st.session_state.generated_rules = []
                    st.rerun()
            with col_discard:
                if st.button("❌ Discard", use_container_width=True):
                    st.session_state.generated_rules = []
                    st.rerun()

    st.markdown("---")

    # Stream status indicators (shown after starting)
    if st.session_state.pipelines:
        st.subheader("Stream Status")
        for stream_id in st.session_state.pipelines:
            total = len(st.session_state.stream_chunks.get(stream_id, []))
            done = st.session_state.stream_indices.get(stream_id, 0)
            ticker = _ticker_from_stream_id(stream_id)
            c1, c2 = st.columns([3, 1])
            with c1:
                st.text(f"{ticker} ({done}/{total})")
            with c2:
                if done >= total:
                    st.success("Done")
                elif st.session_state.is_running:
                    st.info("Live")
                else:
                    st.warning("Paused")
            pipeline = st.session_state.pipelines[stream_id]
            custom_count = sum(1 for r in pipeline.alert_rules if r.rule_id.startswith("nl_rule_"))
            if custom_count > 0:
                st.caption(f"+ {custom_count} custom rules from briefing")
        st.markdown("---")

    all_configs_valid = (
        len(streams_config_ui) == num_streams
        and all(mc is not None for mc in loaded_configs)
    )
    col_start, col_stop, col_reset = st.columns(3)
    with col_start:
        start_clicked = st.button(
            "▶️ Start",
            disabled=st.session_state.is_running or not all_configs_valid,
            use_container_width=True,
        )
    with col_stop:
        stop_clicked = st.button(
            "⏹️ Stop",
            disabled=not st.session_state.is_running,
            use_container_width=True,
        )
    with col_reset:
        reset_clicked = st.button("🔄 Reset", use_container_width=True)

    if start_clicked and all_configs_valid:
        final_configs = [
            {"transcript_path": streams_config_ui[i]["transcript_path"],
             "monitor_config": loaded_configs[i]}
            for i in range(len(streams_config_ui))
        ]
        start_monitoring(final_configs, use_mock_llm, context_window)
        st.rerun()

    if stop_clicked:
        st.session_state.is_running = False

    if reset_clicked:
        reset_session()
        st.rerun()

# ── Derive display data ───────────────────────────────────────────────────────
all_alerts = st.session_state.all_alerts
stream_color_map: dict = st.session_state.stream_color_map
multi_stream = len(st.session_state.pipelines) > 1

filtered_alerts = [
    a for a in all_alerts
    if a.priority in priority_filter and a.trigger_layer in layer_filter
]

total_chunks = sum(len(r) for r in st.session_state.stream_results.values())
total_alerts = len(filtered_alerts)
red_count = sum(1 for a in filtered_alerts if a.priority == "red")
yellow_count = sum(1 for a in filtered_alerts if a.priority == "yellow")
info_count = sum(1 for a in filtered_alerts if a.priority == "info")
escalated_count = sum(len(s) for s in st.session_state.stream_escalated.values())

# ── Three-column layout ───────────────────────────────────────────────────────
col_transcript, col_alerts_col, col_detail = st.columns([2, 1.5, 1.5])

# ── Left: Transcript Feed(s) ──────────────────────────────────────────────────
with col_transcript:
    active_stream_ids = list(st.session_state.stream_results.keys())

    if not active_stream_ids:
        st.subheader("📝 Live Transcript")
        st.container(height=600).info("Press ▶️ Start to begin monitoring.")
    elif len(active_stream_ids) == 1:
        st.subheader("📝 Live Transcript")
        sid = active_stream_ids[0]
        results = st.session_state.stream_results[sid]
        alert_map = st.session_state.stream_alert_maps[sid]
        esc_set = st.session_state.stream_escalated[sid]
        if not results:
            st.container(height=600).info("Waiting for first chunk...")
        else:
            feed_id = f"transcript-feed-{sid}"
            scroll_to = st.session_state.get("scroll_to_chunk")
            highlight_idx = scroll_to[1] if (scroll_to and scroll_to[0] == sid) else None
            st.markdown(
                f'<div id="{feed_id}" style="{_TRANSCRIPT_FEED_STYLE.format(height=600)}">'
                + "".join(
                    format_chunk(r["chunk"],
                                 alert_map.get(r["chunk"].chunk_index, []),
                                 r["chunk"].chunk_index in esc_set,
                                 highlight=(r["chunk"].chunk_index == highlight_idx))
                    for r in results
                )
                + "</div>",
                unsafe_allow_html=True,
            )
            scroll_nonce = len(results)
            if scroll_to and scroll_to[0] == sid:
                target_id = f"chunk-{scroll_to[0]}-{scroll_to[1]}"
                components.html(f"""
    <script>
    (function() {{
        var nonce = {scroll_nonce};
        var pw = window.parent;
        var pd = pw.document;
        var fid = '{feed_id}';

        if (!pw._tss) pw._tss = {{}};

        setTimeout(function() {{
            var c = pd.getElementById(fid);
            var t = pd.getElementById('{target_id}');
            if (t && c) {{
                c.scrollTop = t.offsetTop - c.offsetTop - 100;
            }}
            // After jumping, mark as NOT at bottom so auto-scroll pauses
            pw._tss[fid] = false;

            // Re-attach listener on this new DOM node
            c.addEventListener('scroll', function() {{
                pw._tss[fid] = Math.abs(c.scrollHeight - c.clientHeight - c.scrollTop) <= 80;
            }});
        }}, 120);
    }})();
    </script>
    """, height=0)
                st.session_state.scroll_to_chunk = None
            else:
                components.html(f"""
    <script>
    (function() {{
        var nonce = {scroll_nonce};
        var pw = window.parent;
        var pd = pw.document;
        var fid = '{feed_id}';

        if (!pw._tss) pw._tss = {{}};
        if (!(fid in pw._tss)) pw._tss[fid] = true;

        setTimeout(function() {{
            var c = pd.getElementById(fid);
            if (!c) return;

            // ALWAYS re-attach listener (old DOM node is gone, this is a new one)
            c.addEventListener('scroll', function() {{
                pw._tss[fid] = Math.abs(c.scrollHeight - c.clientHeight - c.scrollTop) <= 80;
            }});

            // Only auto-scroll if user was near bottom
            if (pw._tss[fid]) {{
                c.scrollTop = c.scrollHeight;
            }}
        }}, 120);
    }})();
    </script>
    """, height=0)
    else:
        st.subheader("📝 Live Transcripts")
        # Track active tab in plain session state (no widget key) so alert clicks
        # can freely update it without triggering StreamlitAPIException.
        if st.session_state.active_transcript_tab not in active_stream_ids:
            st.session_state.active_transcript_tab = active_stream_ids[0]

        # Render tab-selector buttons
        tab_cols = st.columns(len(active_stream_ids))
        for tab_col, tab_sid in zip(tab_cols, active_stream_ids):
            with tab_col:
                is_active = st.session_state.active_transcript_tab == tab_sid
                if st.button(
                    f"📝 {_ticker_from_stream_id(tab_sid)}",
                    key=f"tab_btn_{tab_sid}",
                    type="primary" if is_active else "secondary",
                    use_container_width=True,
                ):
                    st.session_state.active_transcript_tab = tab_sid
                    st.rerun()

        sid = st.session_state.active_transcript_tab
        results = st.session_state.stream_results[sid]
        alert_map = st.session_state.stream_alert_maps[sid]
        esc_set = st.session_state.stream_escalated[sid]
        if not results:
            st.container(height=550).info("Waiting for first chunk...")
        else:
            feed_id = f"transcript-feed-{sid}"
            scroll_to = st.session_state.get("scroll_to_chunk")
            highlight_idx = scroll_to[1] if (scroll_to and scroll_to[0] == sid) else None
            st.markdown(
                f'<div id="{feed_id}" style="{_TRANSCRIPT_FEED_STYLE.format(height=550)}">'
                + "".join(
                    format_chunk(r["chunk"],
                                 alert_map.get(r["chunk"].chunk_index, []),
                                 r["chunk"].chunk_index in esc_set,
                                 highlight=(r["chunk"].chunk_index == highlight_idx))
                    for r in results
                )
                + "</div>",
                unsafe_allow_html=True,
            )
            scroll_nonce = len(results)
            if scroll_to and scroll_to[0] == sid:
                target_id = f"chunk-{scroll_to[0]}-{scroll_to[1]}"
                components.html(f"""
    <script>
    (function() {{
        var nonce = {scroll_nonce};
        var pw = window.parent;
        var pd = pw.document;
        var fid = '{feed_id}';

        if (!pw._tss) pw._tss = {{}};

        setTimeout(function() {{
            var c = pd.getElementById(fid);
            var t = pd.getElementById('{target_id}');
            if (t && c) {{
                c.scrollTop = t.offsetTop - c.offsetTop - 100;
            }}
            // After jumping, mark as NOT at bottom so auto-scroll pauses
            pw._tss[fid] = false;

            // Re-attach listener on this new DOM node
            c.addEventListener('scroll', function() {{
                pw._tss[fid] = Math.abs(c.scrollHeight - c.clientHeight - c.scrollTop) <= 80;
            }});
        }}, 120);
    }})();
    </script>
    """, height=0)
                st.session_state.scroll_to_chunk = None
            else:
                components.html(f"""
    <script>
    (function() {{
        var nonce = {scroll_nonce};
        var pw = window.parent;
        var pd = pw.document;
        var fid = '{feed_id}';

        if (!pw._tss) pw._tss = {{}};
        if (!(fid in pw._tss)) pw._tss[fid] = true;

        setTimeout(function() {{
            var c = pd.getElementById(fid);
            if (!c) return;

            // ALWAYS re-attach listener (old DOM node is gone, this is a new one)
            c.addEventListener('scroll', function() {{
                pw._tss[fid] = Math.abs(c.scrollHeight - c.clientHeight - c.scrollTop) <= 80;
            }});

            // Only auto-scroll if user was near bottom
            if (pw._tss[fid]) {{
                c.scrollTop = c.scrollHeight;
            }}
        }}, 120);
    }})();
    </script>
    """, height=0)

# ── Middle: Unified Alert Feed ────────────────────────────────────────────────
with col_alerts_col:
    st.subheader("🚨 Alert Feed")
    alert_box = st.container(height=600)
    with alert_box:
        if not filtered_alerts:
            st.info("No alerts yet.")
        else:
            _priority_emoji = {"red": "🔴", "yellow": "🟡", "info": "🔵"}
            reversed_alerts = list(reversed(filtered_alerts))
            for i, alert in enumerate(reversed_alerts):
                orig_index = len(filtered_alerts) - 1 - i
                is_selected = st.session_state.selected_alert_index == orig_index
                sc = stream_color_map.get(alert.stream_id) if multi_stream else None
                ticker_badge = f"[{_ticker_from_stream_id(alert.stream_id)}] " if sc else ""
                headline = alert.headline[:55] + ("…" if len(alert.headline) > 55 else "")
                btn_label = (
                    f"{_priority_emoji.get(alert.priority, '⚪')} {ticker_badge}{headline}\n"
                    f"L{alert.trigger_layer} · {alert.speaker_name} · "
                    f"{alert.timestamp.strftime('%H:%M:%S')}"
                )
                btn_type = "primary" if is_selected else "secondary"
                if st.button(
                    btn_label,
                    key=f"sel_{orig_index}",
                    use_container_width=True,
                    type=btn_type,
                ):
                    st.session_state.selected_alert_index = orig_index
                    st.session_state.active_transcript_tab = alert.stream_id
                    chunk_idx = alert.metadata.get("_chunk_index") if alert.metadata else None
                    if chunk_idx is not None:
                        st.session_state.scroll_to_chunk = (alert.stream_id, chunk_idx)
                    st.rerun()

# ── Right: Alert Detail ───────────────────────────────────────────────────────
with col_detail:
    st.subheader("📋 Alert Detail")
    detail_box = st.container(height=600)
    with detail_box:
        sel_idx = st.session_state.selected_alert_index
        if sel_idx is None or not filtered_alerts or sel_idx >= len(filtered_alerts):
            st.info("Click an alert card to view its details.")
        else:
            alert = filtered_alerts[sel_idx]
            priority_emoji = {"red": "🔴", "yellow": "🟡", "info": "🔵"}

            if multi_stream:
                sc = stream_color_map.get(alert.stream_id, {})
                ticker = _ticker_from_stream_id(alert.stream_id)
                badge_bg = sc.get("badge_bg", "rgba(0,0,0,0.5)")
                st.markdown(
                    f'<span style="background:{badge_bg};color:white;padding:2px 8px;'
                    f'border-radius:4px;font-weight:bold;">{ticker}</span>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                f"**{priority_emoji.get(alert.priority,'⚪')} {alert.priority.upper()}** "
                f"· Layer {alert.trigger_layer} · `{alert.trigger_rule_name}`"
            )
            st.markdown(f"**{alert.headline}**")
            st.markdown("---")

            st.markdown("**Speaker**")
            role_str = f" ({alert.speaker_role})" if alert.speaker_role else ""
            st.markdown(f"{alert.speaker_name}{role_str}")

            st.markdown("**Trigger text**")
            st.markdown(
                f'<div style="background:rgba(128,128,128,0.12);padding:8px;border-radius:4px;'
                f'font-size:0.9em;color:inherit;">{alert.trigger_text}</div>',
                unsafe_allow_html=True,
            )

            if alert.context_before:
                st.markdown("**Context before**")
                for ctx in alert.context_before:
                    st.markdown(
                        f'<div style="opacity:0.65;font-size:0.85em;padding:4px 8px;'
                        f'border-left:2px solid rgba(128,128,128,0.4);color:inherit;">{ctx}</div>',
                        unsafe_allow_html=True,
                    )

            if alert.context_after:
                st.markdown("**Context after**")
                for ctx in alert.context_after:
                    st.markdown(
                        f'<div style="opacity:0.65;font-size:0.85em;padding:4px 8px;'
                        f'border-left:2px solid rgba(128,128,128,0.4);color:inherit;">{ctx}</div>',
                        unsafe_allow_html=True,
                    )

            meta = alert.metadata
            if meta:
                st.markdown("**Metadata**")
                if meta.get("matched_keywords"):
                    st.markdown(f"Keywords: `{', '.join(meta['matched_keywords'])}`")
                if meta.get("net_score") is not None:
                    st.markdown(f"Sentiment score: `{meta['net_score']:.3f}`")
                if meta.get("llm_explanation"):
                    st.markdown("**LLM explanation**")
                    st.info(meta["llm_explanation"])
                if meta.get("detected_signals"):
                    st.markdown(f"Signals: `{', '.join(meta['detected_signals'])}`")
                if meta.get("confidence") is not None:
                    st.markdown(f"Confidence: `{meta['confidence']:.0%}`")

# ── Stats bar ─────────────────────────────────────────────────────────────────
st.markdown("---")
stat_cols = st.columns(6)
total_available = sum(len(c) for c in st.session_state.stream_chunks.values())
with stat_cols[0]:
    st.metric("Chunks Processed",
              f"{total_chunks} / {total_available}" if total_available else total_chunks)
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

# Per-stream breakdown row (multi-stream only)
if multi_stream and st.session_state.pipelines:
    breakdown_cols = st.columns(len(st.session_state.pipelines))
    for col, sid in zip(breakdown_cols, st.session_state.pipelines):
        sc = stream_color_map.get(sid, {})
        ticker = _ticker_from_stream_id(sid)
        done = st.session_state.stream_indices.get(sid, 0)
        total = len(st.session_state.stream_chunks.get(sid, []))
        stream_alerts = [a for a in filtered_alerts if a.stream_id == sid]
        n_red = sum(1 for a in stream_alerts if a.priority == "red")
        n_yel = sum(1 for a in stream_alerts if a.priority == "yellow")
        with col:
            badge_bg = sc.get("badge_bg", "rgba(0,0,0,0.5)")
            st.markdown(
                f'<span style="background:{badge_bg};color:white;padding:2px 8px;'
                f'border-radius:4px;font-weight:bold;">{ticker}</span> '
                f'{done}/{total} · 🔴{n_red} 🟡{n_yel}',
                unsafe_allow_html=True,
            )

# ── Progress bar ──────────────────────────────────────────────────────────────
if total_available > 0:
    progress = total_chunks / total_available
    status_label = "Running..." if st.session_state.is_running else (
        "Complete ✓" if total_chunks >= total_available else "Paused"
    )
    st.progress(progress, text=f"{status_label} ({total_chunks}/{total_available} chunks)")

# ── Auto-advance loop ─────────────────────────────────────────────────────────
if st.session_state.is_running:
    process_next_chunks()
    time.sleep(delay_seconds)
    st.rerun()
