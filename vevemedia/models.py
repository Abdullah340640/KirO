"""Pure data containers used across the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class RedditPost:
    """A minimal, policy-compliant snapshot of a Reddit submission.

    We deliberately do NOT store the full PRAW submission object — only the
    fields we actually need. This keeps us honest about the
    "cache-only-what-you-need" clause of the Responsible Builder Policy.
    """
    id: str
    subreddit: str
    title: str
    body: str
    author: str
    url: str
    permalink: str
    upvotes: int
    num_comments: int
    upvote_ratio: float
    created_utc: float
    retrieved_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def comment_to_upvote_ratio(self) -> float:
        return (self.num_comments / self.upvotes) if self.upvotes else 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProcessedStory:
    """The final, export-ready record for one story."""
    title: str
    original_url: str
    subreddit: str
    sentiment: str
    sentiment_scores: dict[str, float]
    virality_score: float
    hooks: list[str]
    short_script: str
    upvotes: int
    num_comments: int
    upvote_ratio: float
    retrieved_at: str
    attribution: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
