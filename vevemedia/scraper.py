"""Compliant Reddit scraper built on PRAW.

Design choices driven by the Reddit Responsible Builder Policy:

  * Read-only PRAW client — no write scopes requested.
  * Validated User-Agent so Reddit can identify our traffic.
  * Client-side token-bucket rate limiter (below the 100 req/min ceiling).
  * Every network call is wrapped in :func:`with_retry` so we honor
    ``Retry-After`` headers and back off on 429/503.
  * Removed / deleted / NSFW / quarantined / locked / archived submissions
    are filtered *before* they leave this module.
  * Only the minimum set of fields is persisted (see :class:`RedditPost`).
"""

from __future__ import annotations

import logging
import time
from typing import Iterable, Iterator

import praw  # type: ignore

from .compliance import (
    check_submission_compliance,
    scrub_pii,
    validate_user_agent,
)
from .config import PipelineConfig, RedditConfig
from .models import RedditPost
from .rate_limiter import RateLimiter, with_retry

log = logging.getLogger(__name__)


class RedditScraper:
    """Scrapes top daily posts from one or more subreddits, safely."""

    def __init__(
        self,
        reddit_cfg: RedditConfig,
        pipeline_cfg: PipelineConfig,
        *,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        validate_user_agent(reddit_cfg.user_agent)

        # ``check_for_async=False`` silences a PRAW warning when used in scripts.
        self._reddit = praw.Reddit(
            client_id=reddit_cfg.client_id,
            client_secret=reddit_cfg.client_secret,
            user_agent=reddit_cfg.user_agent,
            check_for_async=False,
        )
        # Explicitly read-only — we never need write scopes.
        self._reddit.read_only = True

        self._cfg = pipeline_cfg
        self._limiter = rate_limiter or RateLimiter()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def fetch_viral_posts(self) -> list[RedditPost]:
        """Return the top-N most viral posts across all configured subreddits."""
        window_seconds = self._cfg.time_window_hours * 3600
        cutoff_ts = time.time() - window_seconds

        candidates: list[RedditPost] = []
        for sub in self._cfg.subreddits:
            log.info("Scanning r/%s for posts from the last %dh …", sub, self._cfg.time_window_hours)
            try:
                candidates.extend(self._collect_from_subreddit(sub, cutoff_ts))
            except Exception:
                log.exception("Failed to scrape r/%s — skipping.", sub)

        log.info("Collected %d eligible candidates across all subreddits.", len(candidates))

        # Virality ordering: primary = upvotes; secondary = comment/upvote ratio.
        # (A higher comment ratio signals a more polarizing discussion.)
        candidates.sort(
            key=lambda p: (p.upvotes, p.comment_to_upvote_ratio),
            reverse=True,
        )
        top = candidates[: self._cfg.top_n]
        log.info("Selected top %d viral posts.", len(top))
        return top

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _collect_from_subreddit(self, name: str, cutoff_ts: float) -> Iterator[RedditPost]:
        subreddit = self._reddit.subreddit(name)

        # "top" with time_filter="day" is the cheapest, most relevant listing
        # for 24-hour virality. We cap the listing size to keep well within
        # rate-limit budgets.
        listing = with_retry(lambda: subreddit.top(time_filter="day", limit=100))

        for submission in self._iter_with_rate_limit(listing):
            if submission.created_utc < cutoff_ts:
                continue
            if submission.score < self._cfg.min_upvotes:
                continue

            rejection = check_submission_compliance(submission)
            if rejection is not None:
                log.debug("Skipping %s: %s (%s)", submission.id, rejection.code, rejection.detail)
                continue

            yield self._to_record(submission)

    def _iter_with_rate_limit(self, iterable: Iterable) -> Iterator:
        """Pull items from a PRAW listing, pausing between network fetches."""
        iterator = iter(iterable)
        while True:
            self._limiter.wait()
            try:
                item = with_retry(next, iterator)
            except StopIteration:
                return
            yield item

    @staticmethod
    def _to_record(submission) -> RedditPost:  # type: ignore[no-untyped-def]
        author = getattr(submission, "author", None)
        author_name = getattr(author, "name", "[unknown]") if author else "[unknown]"

        return RedditPost(
            id=submission.id,
            subreddit=str(submission.subreddit),
            title=scrub_pii(submission.title or ""),
            body=scrub_pii(submission.selftext or ""),
            author=author_name,
            url=submission.url,
            permalink=f"https://www.reddit.com{submission.permalink}",
            upvotes=int(submission.score),
            num_comments=int(submission.num_comments),
            upvote_ratio=float(getattr(submission, "upvote_ratio", 0.0) or 0.0),
            created_utc=float(submission.created_utc),
        )
