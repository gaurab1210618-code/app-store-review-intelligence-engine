# src/cluster_reviews.py
"""
Theme clustering: sends cleaned reviews to Gemini in batches, asks for one
theme label per review, and caches each batch so reruns skip finished work.

Usage:
    python -m src.cluster_reviews --limit 20   # small test run
    python -m src.cluster_reviews              # full run
"""
import argparse
import csv
import hashlib
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

load_dotenv()

CLEAN_CSV = Path("data/clean/reviews_clean.csv")
OUT_DIR = Path("data/clusters")
MODEL = "gemini-2.5-flash"
BATCH_SIZE = 25
SLEEP_SECONDS = 4  # pause between calls to stay under free-tier rate limits

THEMES = [
    "onboarding_login",
    "pricing_subscription",
    "trial_limits",
    "reliability_crashes",
    "transcription_accuracy",
    "ux_interface",
    "missing_feature",
    "content_filtering",
    "device_compatibility",
    "privacy_data",
    "ads_intrusive",
    "ai_quality_regression",
    "general_negative_unspecified",
    "general_praise",
    "off_topic_or_unclear",
    "other",
]

REQUIRED_KEYS = {"id", "theme", "severity", "summary"}

PROMPT = """You are classifying app store reviews for a product analyst.
For each numbered review, pick exactly ONE theme from this list:
{themes}

Give a severity from 1 (minor) to 3 (blocks core use).
Return ONLY a JSON array, no prose, one object per review:
[{{"id": <review number>, "theme": "<theme>", "severity": <1-3>, "summary": "<max 12 words>"}}]

Rules:
- general_praise is ONLY for reviews with praise or neutral remarks and no complaint. Never use a complaint theme for a review that only praises the app.
- If a review mixes praise and a complaint, label the complaint, not general_praise.
- Only use a complaint theme when the review explicitly describes that problem. Do not infer problems from the star rating.
- transcription_accuracy is only for errors in speech-to-text or transcribed output. Typing, word suggestions and layout problems are ux_interface.
- ads_intrusive is for complaints about advertisements or pop-ups.
- ai_quality_regression is when the reviewer says the app got worse after AI features or updates.
- general_negative_unspecified is for negative reviews that name no specific problem (e.g. "worst app", "useless").
- off_topic_or_unclear is for reviews that do not describe the product or cannot be understood.
- Use other only when no theme fits.
- Reviews may be in other languages. Classify them anyway.

Reviews:
{reviews}
"""


def load_rows():
    with CLEAN_CSV.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def batch_hash(batch):
    # Cache key includes the model, the prompt, and the review text,
    # so editing the prompt or re-cleaning the data invalidates old results.
    payload = MODEL + PROMPT + json.dumps([r["text"] for r in batch], ensure_ascii=False)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def generate_with_backoff(client, prompt, max_tries=5):
    """Retry on Gemini 503 'high demand' errors with growing waits."""
    for attempt in range(max_tries):
        try:
            return client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0,
                ),
            )
        except genai_errors.ServerError:
            wait = 15 * (2 ** attempt)  # 15s, 30s, 60s, 120s
            print(f"  Gemini busy, waiting {wait}s (try {attempt + 1}/{max_tries})")
            time.sleep(wait)
    raise RuntimeError("Gemini stayed unavailable. Rerun later; finished batches are cached.")


def classify_batch(client, batch, retries=2):
    numbered = "\n".join(
        f"{i + 1}. [{r['app']}, {r['score']} stars] {r['text']}"
        for i, r in enumerate(batch)
    )
    prompt = PROMPT.format(themes="\n".join(f"- {t}" for t in THEMES), reviews=numbered)

    for attempt in range(retries + 1):
        response = generate_with_backoff(client, prompt)
        try:
            results = json.loads(response.text)
        except json.JSONDecodeError:
            results = None

        if isinstance(results, list) and all(
            isinstance(item, dict) and REQUIRED_KEYS <= item.keys() for item in results
        ):
            return results  # only valid output reaches the cache

        print(f"  malformed model output (attempt {attempt + 1}), retrying...")
        time.sleep(SLEEP_SECONDS)

    raise RuntimeError("Model returned malformed output after retries. Batch not cached.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="random sample size for testing")
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY not found. Check your .env file in the project root.")
    client = genai.Client(api_key=api_key)

    rows = load_rows()
    if args.limit:
        rows = random.Random(0).sample(rows, args.limit)  # fixed seed = same sample each run

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT_DIR / "cache"
    cache_dir.mkdir(exist_ok=True)

    labelled, unlabelled = [], 0
    total_batches = (len(rows) + BATCH_SIZE - 1) // BATCH_SIZE

    for n, start in enumerate(range(0, len(rows), BATCH_SIZE), start=1):
        batch = rows[start:start + BATCH_SIZE]
        cache_file = cache_dir / f"{batch_hash(batch)}.json"

        if cache_file.exists():
            results = json.loads(cache_file.read_text(encoding="utf-8"))
            print(f"batch {n}/{total_batches}: cached")
        else:
            print(f"batch {n}/{total_batches}: calling Gemini...")
            results = classify_batch(client, batch)
            cache_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
            time.sleep(SLEEP_SECONDS)

        seen = set()
        for item in results:
            idx = int(item["id"]) - 1
            if not 0 <= idx < len(batch):
                continue
            seen.add(idx)
            theme = item["theme"] if item["theme"] in THEMES else "other"
            labelled.append({
                **batch[idx],
                "theme": theme,
                "severity": item["severity"],
                "summary": item["summary"],
            })
        unlabelled += len(batch) - len(seen)

    out_name = "labelled_test.csv" if args.limit else "labelled.csv"
    out_path = OUT_DIR / out_name
    fields = ["app", "review_id", "score", "at", "text", "theme", "severity", "summary"]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(labelled)

    print(f"\nLabelled: {len(labelled)} | unlabelled (model skipped): {unlabelled}")
    for theme, count in Counter(r["theme"] for r in labelled).most_common():
        print(f"  {theme:24} {count}")
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()