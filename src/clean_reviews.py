# src/clean_reviews.py
"""
Cleaning layer: reads a raw snapshot, removes junk and duplicates,
and records every dropped review with a reason.

Usage:
    python -m src.clean_reviews              # latest snapshot folder
    python -m src.clean_reviews 2026-12-19   # a specific snapshot folder
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from langdetect import DetectorFactory, detect_langs, LangDetectException

DetectorFactory.seed = 0  # makes language detection repeatable between runs

RAW_ROOT = Path("data/raw")
CLEAN_DIR = Path("data/clean")
MIN_WORDS = 3
NEAR_DUP_THRESHOLD = 0.90
PREVIEW_CHARS = 120


def pick_snapshot(arg: str | None) -> Path:
    if arg:
        snapshot = RAW_ROOT / arg
        if not snapshot.is_dir():
            raise SystemExit(f"Snapshot not found: {snapshot}")
        return snapshot
    snapshots = sorted(p for p in RAW_ROOT.iterdir() if p.is_dir())
    if not snapshots:
        raise SystemExit("No snapshot folders in data/raw/. Run the scraper first.")
    return snapshots[-1]


def load_reviews(snapshot: Path) -> list[dict]:
    rows = []
    for path in sorted(snapshot.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        for r in payload["reviews"]:
            rows.append({
                "app": payload["app_name"],
                "review_id": r.get("reviewId"),
                "score": r.get("score"),
                "at": r.get("at"),
                "text": (r.get("content") or "").strip(),
            })
    return rows


def normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)  # drop punctuation and emoji
    return re.sub(r"\s+", " ", text).strip()


def is_non_english(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False

    # Non-Latin scripts (Chinese, Gujarati, Persian, etc.) are a clear signal
    non_latin = sum(1 for ch in letters if ord(ch) > 0x024F)
    if non_latin / len(letters) >= 0.5:
        return True

    # Latin-script languages: only trust the detector on longer reviews,
    # since it misfires on short English text
    if len(text.split()) < 8:
        return False
    try:
        top = detect_langs(text)[0]
    except LangDetectException:
        return False
    return top.lang != "en" and top.prob >= 0.9


def classify(row, seen_ids, seen_texts, near_buckets) -> str | None:
    """Return a drop reason, or None if the review should be kept."""
    text = row["text"]
    norm = normalize(text)

    if row["review_id"] and row["review_id"] in seen_ids:
        return "duplicate_review_id"
    if not any(ch.isalpha() for ch in text):
        return "no_letters"
    if len(norm.split()) < MIN_WORDS:
        return "too_short"
    if is_non_english(text):
        return "non_english"
    if (row["app"], norm) in seen_texts:
        return "duplicate_text"

    # Near-duplicate check. Only compares reviews sharing the same first
    # 30 characters, which keeps it fast but misses some near-duplicates.
    for other in near_buckets[(row["app"], norm[:30])]:
        if SequenceMatcher(None, norm, other).ratio() >= NEAR_DUP_THRESHOLD:
            return "near_duplicate"
    return None


def clean(rows):
    kept, dropped = [], []
    seen_ids, seen_texts = set(), set()
    near_buckets = defaultdict(list)

    for row in rows:
        reason = classify(row, seen_ids, seen_texts, near_buckets)
        if row["review_id"]:
            seen_ids.add(row["review_id"])

        if reason:
            dropped.append({**row, "reason": reason})
        else:
            kept.append(row)
            norm = normalize(row["text"])
            seen_texts.add((row["app"], norm))
            near_buckets[(row["app"], norm[:30])].append(norm)

    return kept, dropped


def build_summary(kept, dropped, snapshot: Path) -> dict:
    apps = sorted({r["app"] for r in kept} | {d["app"] for d in dropped})
    summary = {"snapshot": snapshot.name, "apps": {}}
    for app in apps:
        reasons = Counter(d["reason"] for d in dropped if d["app"] == app)
        kept_n = sum(1 for r in kept if r["app"] == app)
        summary["apps"][app] = {
            "total": kept_n + sum(reasons.values()),
            "kept": kept_n,
            "dropped": dict(reasons),
        }
    return summary


def write_outputs(kept, dropped, snapshot: Path) -> dict:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)

    with (CLEAN_DIR / "reviews_clean.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["app", "review_id", "score", "at", "text"])
        writer.writeheader()
        writer.writerows(kept)

    with (CLEAN_DIR / "drop_log.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["app", "review_id", "reason", "score", "at", "text_preview"]
        )
        writer.writeheader()
        for d in dropped:
            writer.writerow({
                "app": d["app"],
                "review_id": d["review_id"],
                "reason": d["reason"],
                "score": d["score"],
                "at": d["at"],
                "text_preview": d["text"][:PREVIEW_CHARS].replace("\n", " "),
            })

    summary = build_summary(kept, dropped, snapshot)
    (CLEAN_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    snapshot = pick_snapshot(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"Cleaning snapshot: {snapshot}")

    rows = load_reviews(snapshot)
    kept, dropped = clean(rows)
    summary = write_outputs(kept, dropped, snapshot)

    print(f"\nTotal in: {len(rows)} | kept: {len(kept)} | dropped: {len(dropped)}")
    for app, s in summary["apps"].items():
        print(f"  {app:14} total={s['total']:5}  kept={s['kept']:5}  dropped={s['dropped']}")
    print(f"\nWrote {CLEAN_DIR}/reviews_clean.csv, drop_log.csv, summary.json")


if __name__ == "__main__":
    main()