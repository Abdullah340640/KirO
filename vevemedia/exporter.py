"""Write :class:`ProcessedStory` records to JSON and CSV."""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .models import ProcessedStory

log = logging.getLogger(__name__)


_CSV_FIELDS = [
    "title",
    "original_url",
    "subreddit",
    "sentiment",
    "virality_score",
    "hook_1",
    "hook_2",
    "hook_3",
    "short_script",
    "upvotes",
    "num_comments",
    "upvote_ratio",
    "retrieved_at",
    "attribution_notice",
]


def export(stories: Sequence[ProcessedStory], output_dir: Path) -> dict[str, Path]:
    """Write ``stories`` to both JSON and CSV under ``output_dir``.

    Returns a mapping ``{"json": path, "csv": path}``.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    json_path = output_dir / f"vevemedia_stories_{stamp}.json"
    csv_path = output_dir / f"vevemedia_stories_{stamp}.csv"

    _write_json(stories, json_path)
    _write_csv(stories, csv_path)

    log.info("Exported %d stories to %s and %s", len(stories), json_path, csv_path)
    return {"json": json_path, "csv": csv_path}


def _write_json(stories: Sequence[ProcessedStory], path: Path) -> None:
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(stories),
        "stories": [s.to_dict() for s in stories],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(stories: Sequence[ProcessedStory], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=_CSV_FIELDS)
        writer.writeheader()
        for story in stories:
            hooks = story.hooks + [""] * (3 - len(story.hooks))  # pad to exactly 3
            writer.writerow({
                "title": story.title,
                "original_url": story.original_url,
                "subreddit": story.subreddit,
                "sentiment": story.sentiment,
                "virality_score": story.virality_score,
                "hook_1": hooks[0],
                "hook_2": hooks[1],
                "hook_3": hooks[2],
                "short_script": story.short_script,
                "upvotes": story.upvotes,
                "num_comments": story.num_comments,
                "upvote_ratio": story.upvote_ratio,
                "retrieved_at": story.retrieved_at,
                "attribution_notice": story.attribution["notice"],
            })
