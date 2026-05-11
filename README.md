# VEVEMedia Reddit Content Pipeline

A **Reddit Responsible Builder Policy–compliant** Python pipeline that
sources high-engagement stories from `r/AmItheAsshole` and
`r/RelationshipAdvice`, performs sentiment + virality analysis, and
produces Reel/Short-ready scripts and hooks.

## Compliance posture

This project is designed around the [Reddit Responsible Builder Policy](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy)
(Nov 2025) and the Reddit Data API Terms. Specifically, `vevemedia/compliance.py`
enforces:

- **Single registered use case.** One app ID, one use case — no multi-account
  circumvention of access limits.
- **Rate-limit respect.** A client-side token bucket caps us at ~60 req/min,
  well below Reddit's documented 100 req/min OAuth ceiling. Every API call is
  wrapped in an exponential-backoff retry that honors `Retry-After` headers on
  `429` / `503` responses.
- **Descriptive User-Agent.** We validate the configured `REDDIT_USER_AGENT`
  matches Reddit's recommended format (`<platform>:<appID>:<version> (by /u/<user>)`).
- **Respect for deletions.** Posts marked `[deleted]` / `[removed]`, posts with
  a set `removed_by_category`, or whose author is deleted, are dropped before
  processing. (Content was rephrased for compliance with licensing restrictions.)
- **No NSFW / quarantined / locked / archived content.**
- **PII scrubbing.** Emails, phone numbers, external URLs, `@handles` and
  `/u/usernames` are stripped before storage and export.
- **Attribution by default.** Every exported record carries a
  `source_url` linking back to the original Reddit post and a compliance notice.
- **Minimal caching.** We persist only the fields needed for downstream
  editing — never the raw API payload.
- **Read-only mode.** PRAW is explicitly configured `read_only=True`.

## Project layout

```
vevemedia/
  __init__.py
  __main__.py          # CLI: python -m vevemedia
  compliance.py        # Policy rules: UA validation, PII scrubbing, filters
  config.py            # Env-var loading (.env supported via python-dotenv)
  rate_limiter.py      # Token bucket + retry-with-backoff
  scraper.py           # PRAW wrapper: fetch + filter
  analyzer.py          # VADER sentiment + virality scoring
  processor.py         # 150-200 word first-person script + 3 hooks
  exporter.py          # JSON + CSV output
  pipeline.py          # Orchestration
  models.py            # Dataclasses (RedditPost, ProcessedStory)
```

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET / REDDIT_USER_AGENT
```

Reddit app registration: https://www.reddit.com/prefs/apps (choose **script** type).

## Running

```bash
python -m vevemedia
```

Output is written to `./output/vevemedia_stories_<timestamp>.{json,csv}`.

## Output schema (per story)

| Field | Description |
|-------|-------------|
| `title` | Post title (PII-scrubbed) |
| `original_url` | Permalink back to Reddit (attribution required by policy) |
| `subreddit` | Source subreddit |
| `sentiment` | `Angry` / `Heartbreaking` / `Satisfying` / `Controversial` / `Neutral` |
| `sentiment_scores` | Raw VADER scores (`neg`/`neu`/`pos`/`compound`) |
| `virality_score` | 0.0–1.0 composite (upvotes + controversy + engagement + intensity) |
| `hooks` | Three opening lines for A/B testing |
| `short_script` | 150-200 word first-person narration script |
| `upvotes`, `num_comments`, `upvote_ratio` | Engagement metrics |
| `retrieved_at` | ISO-8601 UTC timestamp |
| `attribution` | `{ source, source_url, notice }` |

## Notes on commercial use

Reddit's Data API Terms require a separate commercial license for paid /
commercial use. This pipeline ships in "personal / research" mode; before
monetizing the generated reels, register a commercial app with Reddit and
update `REDDIT_USER_AGENT` accordingly.
