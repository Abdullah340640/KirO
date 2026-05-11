"""End-to-end orchestration: scrape -> analyze -> summarize -> export."""

from __future__ import annotations

import logging
from typing import Sequence

from .analyzer import ContentAnalyzer
from .compliance import build_attribution, summarize_compliance
from .config import PipelineConfig, RedditConfig, load_pipeline_config, load_reddit_config
from .exporter import export
from .models import ProcessedStory, RedditPost
from .processor import StoryProcessor
from .scraper import RedditScraper

log = logging.getLogger(__name__)


def run(
    reddit_cfg: RedditConfig | None = None,
    pipeline_cfg: PipelineConfig | None = None,
) -> list[ProcessedStory]:
    """Execute the full VEVEMedia content pipeline."""
    reddit_cfg = reddit_cfg or load_reddit_config()
    pipeline_cfg = pipeline_cfg or load_pipeline_config()

    log.info(summarize_compliance())

    scraper = RedditScraper(reddit_cfg, pipeline_cfg)
    analyzer = ContentAnalyzer()
    processor = StoryProcessor()

    raw_posts = scraper.fetch_viral_posts()
    stories = _process_all(raw_posts, analyzer, processor)

    paths = export(stories, pipeline_cfg.output_dir)
    log.info("Done. JSON: %s  CSV: %s", paths["json"], paths["csv"])
    return stories


def _process_all(
    posts: Sequence[RedditPost],
    analyzer: ContentAnalyzer,
    processor: StoryProcessor,
) -> list[ProcessedStory]:
    out: list[ProcessedStory] = []
    for post in posts:
        analysis = analyzer.analyze(post)
        script = processor.summarize(post)
        out.append(
            ProcessedStory(
                title=post.title,
                original_url=post.permalink,
                subreddit=post.subreddit,
                sentiment=analysis.sentiment,
                sentiment_scores=analysis.scores,
                virality_score=analysis.virality_score,
                hooks=script.hooks,
                short_script=script.short_script,
                upvotes=post.upvotes,
                num_comments=post.num_comments,
                upvote_ratio=post.upvote_ratio,
                retrieved_at=post.retrieved_at,
                attribution=build_attribution(post.permalink),
            )
        )
    return out
