# src/canary_backtest.py
"""
Backtests a spike ("canary") rule on the labelled snapshot.

For each app and each historical day D (the anchor):
  recent   = complaint reviews in the 7 days ending on D
  baseline = complaint reviews in the up-to-21 days before that window,
             as a weekly rate (needs at least 14 days of history)

A theme is flagged when:
  recent >= MIN_RECENT
  and recent >= RATIO * max(baseline_per_week, 1)

This replays the rule over past dates. It is not live monitoring.

Usage:
    python -m src.canary_backtest
"""
from pathlib import Path

import pandas as pd

LABELLED = Path("data/clusters/labelled.csv")
OUT = Path("data/clusters/canary_backtest.csv")

APPS = ["whispr_flow", "otter_ai", "grammarly"]
NON_COMPLAINT = {"general_praise", "off_topic_or_unclear", "other", "general_negative_unspecified"}

RECENT_DAYS = 7
BASELINE_DAYS = 21
MIN_BASELINE_DAYS = 14
MIN_RECENT = 10
RATIO = 2.0

COLUMNS = ["app", "anchor", "theme", "recent_7d", "baseline_per_week", "ratio"]


def backtest_app(sub):
    """Return flagged rows and the number of anchor days evaluated for one app."""
    flags, anchors = [], 0
    first, last = sub["day"].min(), sub["day"].max()

    for anchor in pd.date_range(first, last, freq="D"):
        recent_start = anchor - pd.Timedelta(days=RECENT_DAYS - 1)
        base_start = max(anchor - pd.Timedelta(days=RECENT_DAYS + BASELINE_DAYS - 1), first)
        base_end = recent_start - pd.Timedelta(days=1)
        base_days = (base_end - base_start).days + 1
        if base_days < MIN_BASELINE_DAYS:
            continue
        anchors += 1

        recent = sub[(sub["day"] >= recent_start) & (sub["day"] <= anchor)]["theme"].value_counts()
        base = sub[(sub["day"] >= base_start) & (sub["day"] <= base_end)]["theme"].value_counts()

        for theme, r in recent.items():
            if r < MIN_RECENT:
                continue
            b_weekly = base.get(theme, 0) / (base_days / 7)
            if r >= RATIO * max(b_weekly, 1):
                flags.append({
                    "anchor": anchor.date(),
                    "theme": theme,
                    "recent_7d": int(r),
                    "baseline_per_week": round(b_weekly, 1),
                    "ratio": round(r / max(b_weekly, 1), 2),
                })
    return flags, anchors


def main():
    df = pd.read_csv(LABELLED)
    df["day"] = pd.to_datetime(df["at"]).dt.normalize()
    df = df[df["app"].isin(APPS) & ~df["theme"].isin(NON_COMPLAINT)]

    all_flags, summary = [], []
    for app in APPS:
        sub = df[df["app"] == app]
        if sub.empty:
            continue
        flags, anchors = backtest_app(sub)
        summary.append((app, len(sub), anchors, len(flags)))
        all_flags += [{"app": app, **f} for f in flags]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    out = pd.DataFrame(all_flags, columns=COLUMNS)
    out.to_csv(OUT, index=False)

    print("Canary backtest on the labelled snapshot (historical replay, not live monitoring)")
    print(f"Rule: {RECENT_DAYS}-day window, >= {MIN_RECENT} complaints, "
          f">= {RATIO}x baseline per week (baseline needs >= {MIN_BASELINE_DAYS} days)\n")
    print(f"{'app':12} {'complaints':>10} {'anchor days':>12} {'flagged days':>13}")
    for app, n, anchors, flagged in summary:
        print(f"{app:12} {n:>10} {anchors:>12} {flagged:>13}")

    if out.empty:
        print("\nNo flags. The rule did not fire on any historical day.")
    else:
        print("\nFlagged (app, theme) pairs, by number of days flagged:")
        counts = out.groupby(["app", "theme"]).size().sort_values(ascending=False)
        print(counts.head(15).to_string())

    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()