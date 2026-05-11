"""Centralized configuration loaded from environment variables.

All Reddit credentials and pipeline tuning knobs are read here so the rest
of the codebase never touches ``os.environ`` directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# Load .env once, on import, if present.
load_dotenv()


def _get_env(name: str, default: str | None = None, *, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise EnvironmentError(
            f"Missing required environment variable: {name}. "
            f"Copy .env.example to .env and fill in your credentials."
        )
    return value or ""


def _split_csv(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class RedditConfig:
    client_id: str
    client_secret: str
    user_agent: str


@dataclass(frozen=True)
class PipelineConfig:
    subreddits: List[str] = field(default_factory=lambda: ["AmItheAsshole", "RelationshipAdvice"])
    time_window_hours: int = 24
    min_upvotes: int = 1000
    top_n: int = 10
    output_dir: Path = field(default_factory=lambda: Path("./output"))


def load_reddit_config() -> RedditConfig:
    """Build a RedditConfig from environment variables.

    Raises:
        EnvironmentError: if any required credential is missing.
    """
    return RedditConfig(
        client_id=_get_env("REDDIT_CLIENT_ID", required=True),
        client_secret=_get_env("REDDIT_CLIENT_SECRET", required=True),
        user_agent=_get_env("REDDIT_USER_AGENT", required=True),
    )


def load_pipeline_config() -> PipelineConfig:
    """Build a PipelineConfig from environment variables (with sensible defaults)."""
    subreddits_raw = _get_env("SUBREDDITS", "AmItheAsshole,RelationshipAdvice")
    return PipelineConfig(
        subreddits=_split_csv(subreddits_raw),
        time_window_hours=int(_get_env("TIME_WINDOW_HOURS", "24")),
        min_upvotes=int(_get_env("MIN_UPVOTES", "1000")),
        top_n=int(_get_env("TOP_N", "10")),
        output_dir=Path(_get_env("OUTPUT_DIR", "./output")),
    )
