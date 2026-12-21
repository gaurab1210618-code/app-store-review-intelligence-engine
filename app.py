# app.py
"""
Streamlit presentation layer for the App Store Review Intelligence Engine.

Run from the project root:
    streamlit run app.py
"""
import re
from pathlib import Path

import pandas as pd
import streamlit as st

CLUSTERS = Path("data/clusters")
BACKLOG_CSV = CLUSTERS / "backlog.csv"
APPS_CSV = CLUSTERS / "app_comparison.csv"
LABELLED_CSV = CLUSTERS / "labelled.csv"
VERBATIM_COLS = ["verbatim_1", "verbatim_2", "verbatim_3"]

CAVEATS = [
    "Themes and severities are assigned by Gemini (gemini-2.5-flash, temperature 0). "
    "Spot-checks so far: transcription_accuracy 10 of 10 correct; reliability_crashes severity "
    "8 of 10 right. The other themes have not been checked.",
    "reliability_crashes combines crashes with slowness, so its count overstates crash-specific impact.",
    "Severity is skewed high on reliability (127 of 169 complaints scored 3), so that theme's score "
    "is mostly its count.",
    "Each review carries one theme. A review with two complaints counts under its main one.",
    "Gboard is a general keyboard, not an AI writing tool. Its complaints dominate the totals, so treat "
    "it as a reference point, not a direct competitor.",
    "SuperWhisper, Audiopen and Granola have fewer than 50 actionable complaints. Read their numbers as directional.",
    "Google Play returns recent reviews, and reviewers choose to post. This describes vocal users, "
    "not the whole market.",
    "This is one snapshot (2026-12-19). Spike detection needs daily snapshots that have not yet accumulated.",
]

MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-!|<>])")

st.set_page_config(page_title="App Review Intelligence", layout="wide")


def esc(text):
    """Escape markdown characters so review text displays literally."""
    return MD_SPECIAL.sub(r"\\\1", str(text))


def require(path):
    if not path.exists():
        st.error(f"Missing {path}. Run the pipeline first: scrape, clean, cluster, aggregate.")
        st.stop()


@st.cache_data
def load_backlog():
    return pd.read_csv(BACKLOG_CSV)


@st.cache_data
def load_apps():
    return pd.read_csv(APPS_CSV)


@st.cache_data
def load_labelled():
    df = pd.read_csv(LABELLED_CSV)
    df["severity"] = df["severity"].astype(int)
    return df


require(BACKLOG_CSV)
require(APPS_CSV)
require(LABELLED_CSV)

backlog = load_backlog()
apps = load_apps()
labelled = load_labelled()

st.title("AI writing and dictation apps: pain-point backlog")
st.caption(
    "Google Play reviews, snapshot 2026-12-19. Themes and severities are model-labelled. "
    "Read the Caveats tab before quoting numbers."
)

tab_backlog, tab_apps, tab_evidence, tab_caveats = st.tabs(
    ["Backlog", "App comparison", "Evidence", "Caveats"]
)

with tab_backlog:
    total = int(backlog["complaints"].sum())
    top = backlog.iloc[0]
    low_sample_n = int(apps["low_sample"].sum())

    c1, c2, c3 = st.columns(3)
    c1.metric("Complaint reviews ranked", f"{total:,}")
    c2.metric("Top theme by score", top["theme"], help=f"Score {top['score']}")
    c3.metric("Apps flagged low-sample", low_sample_n)

    st.subheader("Score by theme (count x average severity)")
    st.bar_chart(backlog.set_index("theme")["score"])

    st.dataframe(
        backlog[["rank", "theme", "complaints", "share_pct", "avg_severity", "score", "top_app"]],
        hide_index=True,
    )

    st.subheader("Representative verbatims")
    st.caption("Top 3 per theme, highest severity first, one per app where possible.")
    for _, row in backlog.iterrows():
        label = f"{row['rank']}. {row['theme']}  (n={row['complaints']}, score={row['score']})"
        with st.expander(label):
            for col in VERBATIM_COLS:
                text = row[col]
                if isinstance(text, str) and text.strip():
                    st.markdown(f"- {esc(text)}")

with tab_apps:
    st.subheader("Complaint mix by app")
    st.dataframe(apps, hide_index=True)

    st.subheader("Complaint rate by app")
    st.bar_chart(apps.set_index("app")["complaint_rate_pct"])
    st.caption(
        "Apps with low_sample = yes have fewer than 50 actionable complaints. "
        "Complaint rate measures how many reviews complain, not how well the app works."
    )

with tab_evidence:
    st.subheader("Drill down to the reviews behind a number")

    all_themes = sorted(labelled["theme"].unique())
    default_theme = all_themes.index("reliability_crashes") if "reliability_crashes" in all_themes else 0
    theme = st.selectbox("Theme", all_themes, index=default_theme)

    all_apps = sorted(labelled["app"].unique())
    chosen_apps = st.multiselect("App", all_apps, default=all_apps)

    chosen_sev = st.multiselect("Severity", [1, 2, 3], default=[1, 2, 3])

    view = labelled[
        (labelled["theme"] == theme)
        & labelled["app"].isin(chosen_apps)
        & labelled["severity"].isin(chosen_sev)
    ]
    st.caption(f"{len(view)} reviews match. Most severe first.")

    view = view.sort_values(["severity", "score"], ascending=[False, True])
    st.dataframe(
        view.rename(columns={"score": "stars"})[["app", "stars", "severity", "summary", "text"]],
        hide_index=True,
    )

with tab_caveats:
    st.subheader("What these numbers can and cannot support")
    for caveat in CAVEATS:
        st.markdown(f"- {caveat}")
    st.caption(
        "Cached data: after you rerun the pipeline, press R in the browser to reload, "
        "or press C to clear the cache."
    )