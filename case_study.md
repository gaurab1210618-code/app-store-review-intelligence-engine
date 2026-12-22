# Case study: pain points in AI writing and dictation apps

## The question

Which product problems do users of AI writing and dictation apps raise most often, how severe are they, and can a spike in one of them be detected automatically from public reviews?

## Approach

The pipeline scrapes up to 1,000 of the newest Google Play reviews for seven apps, cleans them and logs every removal, labels each review with one theme and a severity from 1 to 3 using Gemini 2.5 Flash, ranks themes by complaint count multiplied by average severity, replays a spike rule over the review timestamps, and presents the results in a Streamlit app.

Several choices shaped the result.

I used a live scrape rather than a public dataset. A spike rule needs recent timestamps, and a static dataset would have been a frozen sample with no time dimension.

Every removed review has a logged reason. Of the 1,353 reviews dropped, 1,227 had fewer than three words. Those reviews carry no product problem a clustering step can use, but they do carry rating behaviour, so the case study reports them rather than hiding them.

The first language filter was too aggressive. It discarded 268 reviews as non-English, and many were short English reviews such as "I like it". I replaced it with a rule that treats non-Latin scripts as non-English and only trusts the language detector on reviews of eight words or more. Non-English drops fell to 45, and 209 English reviews were recovered. Reviews that mix scripts are still sometimes lost. That's a known limit.

The taxonomy went through two revisions. The first let praise be filed under complaint themes and put ads and AI quality regressions under "other". The revised version added ads_intrusive, ai_quality_regression and general_negative_unspecified, and it states that praise is never a complaint.

The score is complaint count multiplied by average severity. Count alone favours friction, and severity alone favours rare extremes. The app shows both components beside every score so the ranking can be checked.

## Results

Of 4,384 scraped reviews, 3,031 were kept. About 58% of the kept reviews are praise (1,773), and 1,135 are actionable complaints.

The top themes by score are reliability_crashes (169 complaints, score 465), pricing_subscription (156, score 377) and transcription_accuracy (130, score 316). Granola, Audiopen and SuperWhisper have fewer than 50 actionable complaints each, so their figures are directional only.

## The spike backtest

The spike rule flags a theme when an app receives at least 10 complaints in a theme within seven days, and that count is at least twice its weekly baseline. Replayed over the snapshot's timestamps, it fired for Whispr Flow's ux_interface theme on five consecutive days, 14 to 18 December. The recent counts were 10 to 11 complaints, against a baseline of about 3.5 a week.

Otter and Grammarly never met the threshold. That reflects their volume, not their stability: neither produces 10 complaints in any one theme within a week.

Reading the flagged reviews, most of the spike concerns the floating bubble overlay. The complaints describe three problems: the bubble disappearing or not appearing (one report on Samsung One UI 9.0 did not recover after reinstalling), the bubble moving or getting in the way while typing, and requests for keyboard integration instead of an overlay. The review text does not establish a release date or a platform-wide cause, so the cause is unconfirmed.

The earliest bubble complaint, from 10 December, falls inside the first flagged window (8 to 14 December), so the cluster sits within the flagged period rather than just before it.

This is a backtest on one snapshot, not live monitoring. The rule has not been run on daily data over time.

## Validation

Two checks were made. Transcription_accuracy labels were checked on 10 sampled reviews, and all 10 were correct. Reliability_crashes severities were checked on 10 sampled reviews, and 8 were judged right: one was too high and one was debatable.

Ten samples per check is small. A perfect 10 of 10 is consistent with an underlying accuracy anywhere from roughly 70% to 100%. The checks show that the labels are plausible. They do not show that they are reliable.

Reading the representative verbatims surfaced a further problem. Several quotes sit at the edge of their theme: a review about weekly usage limits under reliability, and a review about paywalled transcripts under transcription. The verbatims are the highest-severity reviews, which tend to be the longest complaints rather than the most typical. The ranking does not depend on them, but they are not evidence that the labels hold, so I don't count them as validation.

Nothing beyond these two checks has been validated. The other themes, and the severity scores outside reliability, are untested.

## Limitations

The reliability theme combines crashes with slowness, so its count overstates crash-specific impact. About 75% of its complaints scored 3, which means its score is mostly its count.

Each review carries one theme, so a review with two complaints counts only under its main one. The ux_interface theme is broad and covers layout, overlays and input problems, so a spike in it can be several issues.

Google Play returns recent reviews, and reviewers choose to write them. The results describe vocal users, not the market. Gboard is a general keyboard and serves as a reference point, not a competitor.

The data is one snapshot, and the spike result is a backtest.

## What I would do next

Hand-label about 100 reviews, stratified across themes and apps, and report agreement with the model and the confusion between themes. Split reliability into crashes and performance. Select representative verbatims by random draw within each severity band rather than by length. Collect daily snapshots for at least four weeks and test the spike rule on live data. Add translation so that non-English complaints are not discarded.