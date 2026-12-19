# src/scrape_reviews.py
import json
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse, parse_qs

from google_play_scraper import reviews, Sort

from src.config import APPS, REVIEWS_PER_APP, LANG, COUNTRY

RAW_ROOT = Path("data/raw")


def to_package_id(value: str) -> str:
    """Accept either a bare package ID or a full Play Store URL."""
    if value.startswith("http"):
        return parse_qs(urlparse(value).query)["id"][0]
    return value


def scrape_app(app_id: str, count: int) -> list[dict]:
    result, _ = reviews(
        app_id,
        lang=LANG,
        country=COUNTRY,
        sort=Sort.NEWEST,
        count=count,
    )
    return result


def main():
    # One folder per day, e.g. data/raw/2026-12-19/
    snapshot_date = datetime.now().astimezone().strftime("%Y-%m-%d")
    out_dir = RAW_ROOT / snapshot_date
    out_dir.mkdir(parents=True, exist_ok=True)
    scraped_at = datetime.now(timezone.utc).isoformat()

    for name, raw_id in APPS.items():
        app_id = to_package_id(raw_id)
        print(f"Scraping {name} ({app_id})...")
        reviews_data = scrape_app(app_id, REVIEWS_PER_APP)

        if not reviews_data:
            print(f"  WARNING: 0 reviews for {name}. Check the package ID.")

        payload = {
            "app_name": name,
            "app_id": app_id,
            "scraped_at": scraped_at,
            "review_count": len(reviews_data),
            "reviews": reviews_data,
        }

        out_path = out_dir / f"{name}.json"
        out_path.write_text(
            json.dumps(payload, default=str, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"  saved {len(reviews_data)} reviews -> {out_path}")

    print(f"\nSnapshot complete: {out_dir}")


if __name__ == "__main__":
    main()