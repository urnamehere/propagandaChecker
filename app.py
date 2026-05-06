import os
import sys
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.export import generate_csv, generate_pdf
from src.gdelt_client import GDELTClient
from src.mediacloud_client import MediaCloudClient
from src.signals import SignalAnalyzer

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Propaganda & Suppression Checker",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
/* Verdict banner */
.banner {
    padding: 1.1rem 1.3rem;
    border-radius: 10px;
    margin-bottom: 1rem;
}
.banner-red    { background:#fee2e2; border-left:5px solid #dc2626; }
.banner-orange { background:#ffedd5; border-left:5px solid #ea580c; }
.banner-yellow { background:#fef9c3; border-left:5px solid #b45309; }
.banner-green  { background:#dcfce7; border-left:5px solid #16a34a; }

.banner-score { font-size:3rem; font-weight:900; line-height:1; }
.banner-title { font-size:1.2rem; font-weight:700; margin-bottom:0.3rem; }
.banner-desc  { font-size:0.95rem; margin-top:0.4rem; line-height:1.5; }

/* Gauge container fix */
.js-plotly-plot { margin: 0 auto; }

/* Tab signal labels */
.signal-label {
    background: #f1f5f9;
    border-left: 4px solid #64748b;
    padding: 0.8rem 1rem;
    border-radius: 0 6px 6px 0;
    margin: 0.6rem 0 1rem 0;
    line-height: 1.6;
    font-size: 0.95rem;
}
.signal-label-red    { border-left-color: #dc2626; background: #fef2f2; }
.signal-label-orange { border-left-color: #ea580c; background: #fff7ed; }
.signal-label-yellow { border-left-color: #b45309; background: #fefce8; }
.signal-label-green  { border-left-color: #16a34a; background: #f0fdf4; }
</style>
""", unsafe_allow_html=True)

# ── Cached data fetchers ──────────────────────────────────────────────────────

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_gdelt(query: str, start_str: str, end_str: str):
    client = GDELTClient()
    articles = client.search_articles(query, start_str, end_str)
    timeline = client.get_timeline(query, start_str, end_str)
    countries = client.get_country_coverage(query, start_str, end_str)
    return articles, timeline, countries


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_mediacloud(api_key: str, query: str, start_str: str, end_str: str):
    client = MediaCloudClient(api_key)
    stories = client.search_stories(query, start_str, end_str)
    timeline = client.get_timeline(query, start_str, end_str)
    return stories, timeline


# ── Helpers ───────────────────────────────────────────────────────────────────

def score_color(s: float) -> str:
    if s >= 70:
        return "#dc2626"
    if s >= 45:
        return "#ea580c"
    if s >= 25:
        return "#b45309"
    return "#16a34a"


def label_css(s: float) -> str:
    if s >= 70:
        return "signal-label signal-label-red"
    if s >= 45:
        return "signal-label signal-label-orange"
    if s >= 25:
        return "signal-label signal-label-yellow"
    return "signal-label signal-label-green"


def gauge(value: float, title: str) -> go.Figure:
    col = score_color(value)
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number={"suffix": "/100", "font": {"size": 18, "color": col}},
        title={"text": title, "font": {"size": 11}},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#94a3b8"},
            "bar": {"color": col, "thickness": 0.25},
            "bgcolor": "white",
            "steps": [
                {"range": [0, 25], "color": "#dcfce7"},
                {"range": [25, 45], "color": "#fef9c3"},
                {"range": [45, 70], "color": "#ffedd5"},
                {"range": [70, 100], "color": "#fee2e2"},
            ],
            "threshold": {
                "line": {"color": col, "width": 3},
                "thickness": 0.85,
                "value": value,
            },
        },
    ))
    fig.update_layout(
        height=195,
        margin=dict(l=12, r=12, t=40, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("## 🔍 Propaganda Checker")
    st.caption("Cross-references GDELT and Media Cloud to surface coordinated narratives, source capture, and suppression patterns.")
    st.divider()

    api_key = st.text_input(
        "Media Cloud API Key",
        type="password",
        placeholder="Paste your key here…",
        help="Free key available at mediacloud.org — required for source diversity analysis.",
    )
    if not api_key:
        st.info("No key? Get a free one at [mediacloud.org](https://mediacloud.org)", icon="ℹ️")

    st.divider()

    query = st.text_input(
        "Search Topic / Query",
        placeholder='e.g.  "ivermectin"  or  Ukraine propaganda',
        help="Quoted phrases for exact matches. Boolean AND / OR supported.",
    )

    st.markdown("**Date Range** *(default: last 30 days)*")
    today = date.today()
    c1, c2 = st.columns(2)
    with c1:
        start_date = st.date_input("From", value=today - timedelta(days=30), max_value=today)
    with c2:
        end_date = st.date_input("To", value=today, max_value=today)

    date_ok = start_date < end_date
    if not date_ok:
        st.error("Start date must be before end date.")

    st.divider()

    can_run = bool(query and api_key and date_ok)
    run = st.button(
        "Run Analysis",
        type="primary",
        use_container_width=True,
        disabled=not can_run,
        help="Enter a query and API key to enable." if not can_run else "Click to analyse.",
    )

    with st.expander("What does each signal measure?"):
        st.markdown("""
| Signal | Detects |
|--------|---------|
| **Narrative Concentration** | Identical language / framing repeated across outlets |
| **Source Homogeneity** | Coverage dominated by a tight cluster of sources (HHI index) |
| **Velocity Spikes** | Unnatural publication surges (z-score vs 7-day baseline) |
| **Suppression Signal** | Sharp unexplained drops in coverage volume over time |
| **Geographic Asymmetry** | Amplification in some regions, blackout in others (Gini coefficient) |

**Overall score** is a weighted composite (25 / 20 / 20 / 20 / 15).
Scores above 70 on any signal indicate high-confidence anomalies.
""")

# ── Landing state ─────────────────────────────────────────────────────────────

if not run:
    st.title("Propaganda & Media Suppression Checker")
    st.markdown(
        "Enter a **Media Cloud API key** and a **search topic** in the sidebar, then hit **Run Analysis**."
    )
    st.markdown("---")
    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("### What this tool does")
        st.markdown("""
This tool pulls article data from two independent sources:

- **GDELT** — Global database tracking media coverage in real time across thousands of outlets worldwide. No key required.
- **Media Cloud** — Academic media tracking platform with deep source metadata and story archives. Free API key required.

It then applies five independent statistical tests to identify whether coverage of your topic shows patterns consistent with:
- **Coordinated propaganda** (uniform narratives, concentrated sources, unnatural velocity)
- **Active suppression** (sharp unexplained coverage drops)
- **Information warfare** (geographic amplification / blackout asymmetry)
""")
    with col_r:
        st.markdown("### Interpreting scores")
        st.markdown("""
| Score | Meaning |
|-------|---------|
| **0 – 29** | No significant indicators |
| **30 – 49** | Moderate signals — warrants scrutiny |
| **50 – 69** | Strong indicators — multiple anomalies |
| **70 – 100** | High-confidence propaganda or suppression |

Scores reflect **statistical deviation from normal media behavior** — not political judgment. The data speaks; the tool reports what the data says.
""")
    st.stop()

# ── Analysis ──────────────────────────────────────────────────────────────────

start_str = start_date.isoformat()
end_str = end_date.isoformat()

with st.spinner("Querying GDELT…"):
    gdelt_articles, gdelt_timeline, gdelt_countries = fetch_gdelt(query, start_str, end_str)

mc_stories: list = []
mc_timeline = pd.DataFrame(columns=["date", "count"])

with st.spinner("Querying Media Cloud…"):
    try:
        mc_stories, mc_timeline = fetch_mediacloud(api_key, query, start_str, end_str)
    except ValueError as exc:
        st.error(f"Media Cloud API error: {exc}")
        st.stop()
    except Exception as exc:
        st.warning(f"Media Cloud returned partial data ({exc}). Continuing with GDELT only.")

total = len(gdelt_articles) + len(mc_stories)

if total == 0 and gdelt_timeline.empty:
    st.warning(
        "No articles found for this query and date range. "
        "Try broader keywords, removing quotes, or extending the date window."
    )
    st.stop()

with st.spinner("Running signal analysis…"):
    analyzer = SignalAnalyzer(
        gdelt_articles, gdelt_timeline, gdelt_countries,
        mc_stories, mc_timeline,
        query, start_date, end_date,
    )
    results = analyzer.analyze_all()

verdict, description, color_key = results["overall_verdict"]
overall = results["overall_score"]
scores = results["scores"]

# ── Overall verdict banner ────────────────────────────────────────────────────

st.markdown(f"""
<div class="banner banner-{color_key}">
  <div class="banner-title">{verdict}</div>
  <div class="banner-score" style="color:{score_color(overall)};">{overall:.0f}<span style="font-size:1.2rem;font-weight:400;color:#64748b;"> / 100</span></div>
  <div class="banner-desc">{description}</div>
</div>
""", unsafe_allow_html=True)

st.caption(
    f"Analysed **{total} articles** ({len(gdelt_articles)} GDELT + {len(mc_stories)} Media Cloud) "
    f"— {start_date} to {end_date}"
)

st.divider()

# ── Gauge row ─────────────────────────────────────────────────────────────────

st.subheader("Signal Scores")
g1, g2, g3, g4, g5 = st.columns(5)

for col, title, key in [
    (g1, "Narrative<br>Concentration", "narrative"),
    (g2, "Source<br>Homogeneity", "homogeneity"),
    (g3, "Velocity<br>Spikes", "velocity"),
    (g4, "Suppression<br>Signal", "suppression"),
    (g5, "Geographic<br>Asymmetry", "geographic"),
]:
    col.plotly_chart(gauge(scores[key], title), use_container_width=True)

st.divider()

# ── Signal detail tabs ────────────────────────────────────────────────────────

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📢 Narrative", "🏢 Sources", "📈 Velocity", "📉 Suppression", "🌍 Geography",
])

# Tab 1 — Narrative Concentration
with tab1:
    sc = scores["narrative"]
    st.markdown(f"### Narrative Concentration &nbsp; `{sc:.0f}/100`")
    st.markdown(f'<div class="{label_css(sc)}">{results["narrative"]["label"]}</div>', unsafe_allow_html=True)

    phrases = results["narrative"]["top_phrases"]
    if phrases:
        st.markdown("**Top recurring phrases detected across coverage:**")
        cols = st.columns(4)
        for i, p in enumerate(phrases[:8]):
            cols[i % 4].markdown(f"```\n{p}\n```")

    titles = [a.get("title", "") for a in gdelt_articles[:15] if a.get("title")]
    if titles:
        st.markdown("**Sample article titles (GDELT):**")
        for t in titles:
            st.markdown(f"- {t}")
    else:
        st.info("No article titles retrieved from GDELT for this query.")

# Tab 2 — Source Homogeneity
with tab2:
    sc = scores["homogeneity"]
    st.markdown(f"### Source Homogeneity &nbsp; `{sc:.0f}/100`")
    st.markdown(f'<div class="{label_css(sc)}">{results["homogeneity"]["label"]}</div>', unsafe_allow_html=True)

    top_sources = results["homogeneity"]["top_sources"]
    if top_sources:
        src_df = pd.DataFrame(list(top_sources.items()), columns=["Source", "Articles"])
        src_df = src_df.sort_values("Articles", ascending=True)
        fig = px.bar(
            src_df, x="Articles", y="Source", orientation="h",
            title="Top Sources by Article Count",
            color="Articles",
            color_continuous_scale=["#dcfce7", "#fef9c3", "#fee2e2"],
        )
        fig.update_layout(height=max(280, len(top_sources) * 30 + 80), showlegend=False,
                          margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No source data retrieved. Ensure the query returned results.")

# Tab 3 — Velocity Spikes
with tab3:
    sc = scores["velocity"]
    st.markdown(f"### Velocity Spikes &nbsp; `{sc:.0f}/100`")
    st.markdown(f'<div class="{label_css(sc)}">{results["velocity"]["label"]}</div>', unsafe_allow_html=True)

    v_df = results["velocity"]["timeline_df"]
    if isinstance(v_df, pd.DataFrame) and not v_df.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=v_df["date"], y=v_df["count"],
            name="Articles / day", fill="tozeroy",
            line=dict(color="#3b82f6", width=1.5),
            fillcolor="rgba(59,130,246,0.12)",
        ))
        if "rolling_mean" in v_df.columns:
            fig.add_trace(go.Scatter(
                x=v_df["date"], y=v_df["rolling_mean"],
                name="7-day avg",
                line=dict(color="#94a3b8", dash="dash", width=1.5),
            ))
        if "z_score" in v_df.columns:
            spikes = v_df[v_df["z_score"] > 2.0]
            if not spikes.empty:
                fig.add_trace(go.Scatter(
                    x=spikes["date"], y=spikes["count"],
                    mode="markers", name="Spike (>2σ)",
                    marker=dict(color="#dc2626", size=10, symbol="star", line=dict(color="white", width=1)),
                ))
        fig.update_layout(
            title="Daily Coverage Volume with Spike Detection",
            xaxis_title="Date", yaxis_title="Articles",
            height=380, legend=dict(orientation="h", yanchor="bottom", y=1.02),
            margin=dict(l=0, r=0, t=60, b=0),
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No timeline data available. GDELT may have returned no results for this query + date range.")

# Tab 4 — Suppression Signal
with tab4:
    sc = scores["suppression"]
    st.markdown(f"### Suppression Signal &nbsp; `{sc:.0f}/100`")
    st.markdown(f'<div class="{label_css(sc)}">{results["suppression"]["label"]}</div>', unsafe_allow_html=True)

    stats = results["suppression"]["stats"]
    if stats:
        m1, m2, m3 = st.columns(3)
        pct = stats.get("pct_change", 0)
        m1.metric("Period 1 — Avg Daily Articles", f"{stats.get('first_half_avg', 0):.0f}")
        m2.metric(
            "Period 2 — Avg Daily Articles",
            f"{stats.get('second_half_avg', 0):.0f}",
            delta=f"{pct:+.0f}%",
            delta_color="inverse",
        )
        m3.metric("Overall Change", f"{pct:+.0f}%", delta_color="off")

    v_df = results["velocity"]["timeline_df"]
    if isinstance(v_df, pd.DataFrame) and not v_df.empty:
        mid = v_df["date"].iloc[len(v_df) // 2]
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=v_df["date"], y=v_df["count"],
            name="Articles / day", fill="tozeroy",
            line=dict(color="#8b5cf6", width=1.5),
            fillcolor="rgba(139,92,246,0.12)",
        ))
        fig.add_vline(
            x=str(mid), line_dash="dot", line_color="#64748b",
            annotation_text="Period split", annotation_position="top right",
            annotation_font_size=11,
        )
        fig.update_layout(
            title="Coverage Volume — Suppression View",
            xaxis_title="Date", yaxis_title="Articles",
            height=340, margin=dict(l=0, r=0, t=50, b=0),
        )
        st.plotly_chart(fig, use_container_width=True)

# Tab 5 — Geographic Asymmetry
with tab5:
    sc = scores["geographic"]
    st.markdown(f"### Geographic Asymmetry &nbsp; `{sc:.0f}/100`")
    st.markdown(f'<div class="{label_css(sc)}">{results["geographic"]["label"]}</div>', unsafe_allow_html=True)

    country_data = results["geographic"]["country_data"]
    if country_data:
        geo_df = pd.DataFrame(list(country_data.items()), columns=["Country", "Articles"])
        geo_df = geo_df.sort_values("Articles", ascending=False)

        fig = px.bar(
            geo_df, x="Country", y="Articles",
            title="Coverage Volume by Country (GDELT)",
            color="Articles",
            color_continuous_scale=["#dbeafe", "#1d4ed8"],
        )
        fig.update_layout(height=380, showlegend=False, margin=dict(l=0, r=0, t=50, b=0))
        st.plotly_chart(fig, use_container_width=True)

        # Supplementary world map if we have recognisable country names
        try:
            fig_map = px.choropleth(
                geo_df,
                locations="Country",
                locationmode="country names",
                color="Articles",
                color_continuous_scale="Blues",
                title="Global Coverage Distribution",
            )
            fig_map.update_layout(height=380, margin=dict(l=0, r=0, t=50, b=0))
            st.plotly_chart(fig_map, use_container_width=True)
        except Exception:
            pass  # GDELT country names may not always map to ISO names
    else:
        st.info(
            "No geographic data returned. GDELT's geographic timeline requires results — "
            "try a broader query or longer date range."
        )

# ── Export ────────────────────────────────────────────────────────────────────

st.divider()
st.subheader("Export Results")

e1, e2 = st.columns(2)

with e1:
    try:
        pdf_bytes = generate_pdf(results, query, start_date, end_date)
        st.download_button(
            label="📄 Download PDF Report",
            data=pdf_bytes,
            file_name=f"propaganda_report_{query[:30].replace(' ', '_')}_{start_date}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    except Exception as exc:
        st.error(f"PDF generation failed: {exc}")

with e2:
    try:
        csv_bytes = generate_csv(results, query, start_date, end_date)
        st.download_button(
            label="📊 Download Raw Data (CSV)",
            data=csv_bytes,
            file_name=f"propaganda_data_{query[:30].replace(' ', '_')}_{start_date}.csv",
            mime="text/csv",
            use_container_width=True,
        )
    except Exception as exc:
        st.error(f"CSV export failed: {exc}")
