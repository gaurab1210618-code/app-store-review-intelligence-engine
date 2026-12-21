# App Store Review Intelligence Engine

A pipeline that pulls Google Play reviews for AI writing and dictation apps, cleans them, labels each review by theme and severity with an LLM, ranks the resulting pain points, and presents them in a Streamlit app. It includes a spike-detection rule, tested as a backtest on one snapshot.

**Status:** prototype. The pipeline runs end to end. Labels are partially validated, and the spike rule has been tested on historical data only.

## What it does

| Step | Script | Output |
|---|---|---|
| 1. Scrape | `src/scrape_reviews.py` | Raw reviews in `data/raw/<date>/<app>.json` |
| 2. Clean | `src/clean_reviews.py` | `data/clean/reviews_clean.csv`, plus a drop log with a reason for every removed review |
| 3. Label | `src/cluster_reviews.py` | `data/clusters/labelled.csv`: one theme and severity (1 to 3) per review, via Gemini |
| 4. Rank | `src/aggregate_backlog.py` | `backlog.csv`, `backlog.md`, `app_comparison.csv` |
| 5. Spike rule | `src/canary_backtest.py` | `canary_backtest.csv`: historical replay of the rule |
| 6. Present | `app.py` | Streamlit app: backlog, app comparison, evidence drill-down, caveats |

## Data

- **Apps:** Whispr Flow, Otter, Gboard, Grammarly, Granola, Audiopen, SuperWhisper. Gboard is a general keyboard and serves as a reference point, not a direct competitor.
- **Snapshot used for labels:** 2026-12-19. A second snapshot (2026-12-21) exists from a manual run but is not labelled.
- **Volume:** 4,384 raw reviews. Cleaning kept 3,031 and dropped 1,353: 1,227 of the drops were under three words.
- **Coverage:** Google Play caps each scrape at the newest 1,000 reviews per app. Granola, Audiopen and SuperWhisper have fewer than 250 reviews each in total.

## Cleaning rules

Reviews are dropped for: no letters, fewer than three words, non-English text, exact duplicate text, or a near-duplicate of an earlier review from the same app. Every drop is logged with its reason.

Language detection is deliberately conservative. Non-Latin scripts count as non-English. For Latin-script text, the detector is trusted only on reviews of eight words or more. This stopped the rule from discarding short English reviews, which were the majority of early false positives.

## Labelling

Gemini (`gemini-2.5-flash`, temperature 0) assigns each review one of 16 themes and a severity from 1 to 3. Responses are validated before caching, and 503 errors are retried with backoff. Results are cached per batch, so reruns only call the model for new or changed input.

The taxonomy went through two revisions. The second added `ads_intrusive`, `ai_quality_regression`, and `general_negative_unspecified`, and tightened the rule that praise is never filed under a complaint theme.

## Results

- **Complaint reviews ranked:** 1,135. Praise, off-topic and unspecified-negative reviews are excluded from the ranking.
- **Top themes by score (count x average severity):** reliability_crashes (465), pricing_subscription (377), transcription_accuracy (316), ux_interface (303), missing_feature (293).
- **Score method:** score = complaint count x average severity. Count and average severity are shown next to every score, so the ranking can be checked.
- **Canary backtest:** the rule (10 or more complaints in one theme within 7 days, at least 2x the weekly baseline) flagged Whispr Flow on five consecutive days, all in ux_interface, between Dec 14 and 18. Otter and Grammarly had too few complaints in any one theme to test.
- **Worked example:** the Whispr Flow spike is mostly about the floating bubble overlay. The complaints describe three failure modes: the bubble disappearing or not appearing (one report on Samsung One UI 9.0 did not recover after reinstalling), its position and interference with typing, and requests for keyboard integration instead.

## Validation

- **transcription_accuracy:** 10 of 10 sampled labels correct.
- **reliability_crashes severity:** 8 of 10 sampled scores judged right. One was too high, and one was debatable.
- **Not yet validated:** the other themes and the rest of the severity scores.

## Known limitations

- **Labels are model-assigned.** Only two themes have been spot-checked. Hand-labelling around 100 reviews and measuring agreement with the model is the next step.
- **Reliability is a mixed bucket.** It combines crashes with slowness. Its count overstates crash-specific impact, and the bucket should be split in a later version.
- **Severity is skewed high on reliability.** About 75% of reliability complaints scored 3, so that theme's score mostly reflects its count.
- **One theme per review.** A review with two complaints counts under its main one.
- **ux_interface is broad.** It covers layout, overlays, and input problems, so a spike there can be several issues.
- **Sampling bias.** Google Play returns recent reviews, and reviewers choose to write them. The results describe vocal users, not the whole market.
- **Small apps are directional.** SuperWhisper, Audiopen and Granola have fewer than 50 actionable complaints each.
- **The spike rule is a backtest, not monitoring.** It was replayed over one snapshot's timestamps. Live monitoring is designed but has not been run over time. Attributing the spike to a release is not supported, because the review text does not establish one.

## Setup

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root containing `GEMINI_API_KEY=your_key`. The file is git-ignored and must never be committed.

Run the pipeline in order:

```
python -m src.scrape_reviews
python -m src.clean_reviews
python -m src.cluster_reviews
python -m src.aggregate_backlog
python -m src.canary_backtest
streamlit run app.py
```

## Next steps

1. Hand-label about 100 reviews and report agreement with the model.
2. Split reliability into crashes and performance.
3. Run the scraper on a schedule for several weeks, then rerun the spike rule on live snapshots.
4. Add translation so that non-English complaints are not discarded.