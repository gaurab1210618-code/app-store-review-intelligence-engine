# src/aggregate_backlog.py
"""
Aggregates labelled reviews into a prioritized pain-point backlog.

Score = complaint count x average severity, per theme.

Outputs (in data/clusters/):
  backlog.csv         ranked themes with count, severity, score, verbatims
  backlog.md          readable version of the same backlog
  app_comparison.csv  per-app complaint mix, with low-sample flags

Usage:
    python -m src.aggregate_backlog
"""
import csv
from collections import Counter, defaultdict
from pathlib import Path

LABELLED = Path("data/clusters/labelled.csv")
OUT_DIR = Path("data/clusters")

NON_COMPLAINT = {"general_praise", "off_topic_or_unclear", "other"}
UNSPECIFIED = {"general_negative_unspecified"}  # negative, but names no problem

LOW_SAMPLE_THRESHOLD = 50   # actionable complaints per app
MIN_VERBATIM_CHARS = 40     # skip fragments like "good app"
VERBATIMS_PER_THEME = 3
MAX_VERBATIM_CHARS = 300


def load():
    with LABELLED.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["severity"] = int(float(r["severity"]))
    return rows


def shorten(text):
    text = " ".join(text.split())
    if len(text) <= MAX_VERBATIM_CHARS:
        return text
    return text[:MAX_VERBATIM_CHARS].rstrip() + "..."


def pick_verbatims(reviews):
    """Highest-severity reviews, one per app first, so one app doesn't dominate."""
    candidates = sorted(
        (r for r in reviews if len(r["text"]) >= MIN_VERBATIM_CHARS),
        key=lambda r: (-r["severity"], -len(r["text"])),
    )
    chosen, chosen_ids, used_apps = [], set(), set()

    for r in candidates:  # pass 1: distinct apps
        if r["app"] not in used_apps:
            chosen.append(r)
            chosen_ids.add(id(r))
            used_apps.add(r["app"])
            if len(chosen) == VERBATIMS_PER_THEME:
                return chosen

    for r in candidates:  # pass 2: fill remaining slots if too few apps
        if id(r) not in chosen_ids:
            chosen.append(r)
            chosen_ids.add(id(r))
            if len(chosen) == VERBATIMS_PER_THEME:
                break
    return chosen


def build_backlog(rows):
    complaints = [
        r for r in rows
        if r["theme"] not in NON_COMPLAINT and r["theme"] not in UNSPECIFIED
    ]
    total = len(complaints)

    by_theme = defaultdict(list)
    for r in complaints:
        by_theme[r["theme"]].append(r)

    backlog = []
    for theme, items in by_theme.items():
        count = len(items)
        avg_sev = sum(r["severity"] for r in items) / count
        top_app = Counter(r["app"] for r in items).most_common(1)[0][0]
        backlog.append({
            "theme": theme,
            "complaints": count,
            "share_pct": round(100 * count / total, 1),
            "avg_severity": round(avg_sev, 2),
            "score": round(count * avg_sev, 1),
            "top_app": top_app,
            "verbatims": pick_verbatims(items),
        })

    backlog.sort(key=lambda x: -x["score"])
    for rank, row in enumerate(backlog, start=1):
        row["rank"] = rank
    return backlog, total


def build_app_comparison(rows):
    table = []
    for app in sorted({r["app"] for r in rows}):
        app_rows = [r for r in rows if r["app"] == app]
        complaint_rows = [r for r in app_rows if r["theme"] not in NON_COMPLAINT]
        actionable = [r for r in complaint_rows if r["theme"] not in UNSPECIFIED]
        top = Counter(r["theme"] for r in actionable).most_common(3)
        table.append({
            "app": app,
            "reviews": len(app_rows),
            "complaint_reviews": len(complaint_rows),
            "complaint_rate_pct": round(100 * len(complaint_rows) / len(app_rows), 1),
            "actionable_complaints": len(actionable),
            "low_sample": len(actionable) < LOW_SAMPLE_THRESHOLD,
            "top_complaints": "; ".join(f"{t} ({n})" for t, n in top),
        })
    return table


def write_backlog_csv(backlog):
    path = OUT_DIR / "backlog.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "theme", "complaints", "share_pct", "avg_severity", "score",
                    "top_app", "verbatim_1", "verbatim_2", "verbatim_3"])
        for row in backlog:
            vs = [
                f"[{v['app']}, {v['score']} stars, severity {v['severity']}] {shorten(v['text'])}"
                for v in row["verbatims"]
            ]
            vs += [""] * (VERBATIMS_PER_THEME - len(vs))
            w.writerow([row["rank"], row["theme"], row["complaints"], row["share_pct"],
                        row["avg_severity"], row["score"], row["top_app"], *vs])
    return path


def write_app_csv(apps):
    path = OUT_DIR / "app_comparison.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(apps[0].keys()))
        w.writeheader()
        w.writerows(apps)
    return path


def write_markdown(backlog, total, apps):
    lines = [
        "# Pain-point backlog: AI writing and dictation apps",
        "",
        f"Complaint reviews ranked: {total}.",
        "",
        "**Method.** Each review carries one theme and a severity (1 to 3), assigned by the model. "
        "Score = complaint count x average severity. Praise, off-topic, 'other', and unspecified "
        "negative reviews are excluded from the ranking.",
        "",
        "## Ranked themes",
        "",
        "| Rank | Theme | Complaints | Share | Avg severity | Score |",
        "|---|---|---|---|---|---|",
    ]
    for row in backlog:
        lines.append(
            f"| {row['rank']} | {row['theme']} | {row['complaints']} | "
            f"{row['share_pct']}% | {row['avg_severity']} | {row['score']} |"
        )

    lines += ["", "## Representative verbatims", ""]
    for row in backlog:
        lines.append(f"### {row['rank']}. {row['theme']}")
        for v in row["verbatims"]:
            lines.append(
                f"- [{v['app']}, {v['score']} stars, severity {v['severity']}] {shorten(v['text'])}"
            )
        lines.append("")

    lines += [
        "## App comparison",
        "",
        "| App | Reviews | Complaint reviews | Complaint rate | Actionable complaints | "
        "Low sample | Top complaints |",
        "|---|---|---|---|---|---|---|",
    ]
    for a in apps:
        flag = "yes" if a["low_sample"] else "no"
        lines.append(
            f"| {a['app']} | {a['reviews']} | {a['complaint_reviews']} | "
            f"{a['complaint_rate_pct']}% | {a['actionable_complaints']} | {flag} | "
            f"{a['top_complaints']} |"
        )

    lines += [
        "",
        "## Caveats",
        "",
        "- Themes and severities are model-assigned. Only transcription_accuracy has been "
        "spot-checked (10 of 10 correct).",
        "- Each review gets one theme, so multi-issue reviews count under their main complaint.",
        "- Apps flagged low-sample are directional only.",
        "- Scores are a prioritization heuristic, not a measure of revenue or retention impact.",
        "",
    ]
    path = OUT_DIR / "backlog.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    rows = load()
    backlog, total = build_backlog(rows)
    apps = build_app_comparison(rows)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_backlog_csv(backlog)
    write_app_csv(apps)
    write_markdown(backlog, total, apps)

    print(f"Complaint reviews ranked: {total}\n")
    for row in backlog:
        print(f"  {row['rank']:>2}. {row['theme']:28} n={row['complaints']:4}  "
              f"sev={row['avg_severity']:.2f}  score={row['score']}")
    lows = [a["app"] for a in apps if a["low_sample"]]
    print(f"\nLow-sample apps (<{LOW_SAMPLE_THRESHOLD} actionable complaints): "
          f"{', '.join(lows) or 'none'}")
    print(f"Wrote {OUT_DIR}/backlog.csv, backlog.md, app_comparison.csv")


if __name__ == "__main__":
    main()