"""Sentiment analysis + virality scoring.

Uses VADER (rule-based, offline, no extra model downloads) so the pipeline
stays lightweight and doesn't need a GPU or an internet round-trip beyond
Reddit itself.
"""

from __future__ import annotations

from dataclasses import dataclass

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from .models import RedditPost


# Mood buckets we surface to the editor. These names map directly to
# short-form video thumbnail templates in VEVEMedia's editor.
SENTIMENT_ANGRY = "Angry"
SENTIMENT_HEARTBREAKING = "Heartbreaking"
SENTIMENT_SATISFYING = "Satisfying"
SENTIMENT_CONTROVERSIAL = "Controversial"
SENTIMENT_NEUTRAL = "Neutral"

# Tokens that bias the classifier toward "Heartbreaking" vs. "Angry".
_HEARTBREAK_TOKENS = {
    "cry", "crying", "tears", "passed away", "died", "grief", "lost",
    "divorce", "miscarriage", "funeral", "alone", "lonely",
}
_ANGER_TOKENS = {
    "furious", "pissed", "rage", "hate", "screamed", "yelled", "betrayed",
    "cheated", "lied", "manipulate", "abuse",
}


@dataclass
class AnalysisResult:
    sentiment: str
    scores: dict[str, float]
    virality_score: float


class ContentAnalyzer:
    def __init__(self) -> None:
        self._vader = SentimentIntensityAnalyzer()

    def analyze(self, post: RedditPost) -> AnalysisResult:
        text = f"{post.title}\n\n{post.body}"
        scores = self._vader.polarity_scores(text)
        sentiment = self._classify(text.lower(), scores)
        virality = self._virality_score(post, scores)
        return AnalysisResult(sentiment=sentiment, scores=scores, virality_score=virality)

    # ------------------------------------------------------------------

    @staticmethod
    def _classify(text_lower: str, scores: dict[str, float]) -> str:
        compound = scores["compound"]
        pos = scores["pos"]
        neg = scores["neg"]

        # "Controversial": strongly mixed positive AND negative signal.
        if pos > 0.15 and neg > 0.15 and abs(compound) < 0.4:
            return SENTIMENT_CONTROVERSIAL

        if compound <= -0.4:
            if any(tok in text_lower for tok in _HEARTBREAK_TOKENS):
                return SENTIMENT_HEARTBREAKING
            if any(tok in text_lower for tok in _ANGER_TOKENS):
                return SENTIMENT_ANGRY
            return SENTIMENT_ANGRY  # default for strongly negative

        if compound >= 0.4:
            return SENTIMENT_SATISFYING

        return SENTIMENT_NEUTRAL

    @staticmethod
    def _virality_score(post: RedditPost, scores: dict[str, float]) -> float:
        """0.0–1.0 score, higher == more polarizing / more likely to go viral.

        Weighted mix of:
          * raw upvote magnitude (log-scaled to compress outliers)
          * upvote ratio (closer to 0.5 == more controversial == more viral)
          * comment-to-upvote ratio (engagement density)
          * VADER compound magnitude (emotional intensity)
        """
        import math

        upvote_factor = min(1.0, math.log10(max(post.upvotes, 1) + 1) / 5.0)
        # 0.5 ratio == peak controversy (1.0 score); 1.0 ratio == 0.0.
        controversy = 1.0 - abs(post.upvote_ratio - 0.5) * 2.0 if post.upvote_ratio else 0.5
        comment_density = min(1.0, post.comment_to_upvote_ratio * 10.0)
        emotional_intensity = min(1.0, abs(scores["compound"]))

        weighted = (
            upvote_factor * 0.30
            + controversy * 0.30
            + comment_density * 0.20
            + emotional_intensity * 0.20
        )
        return round(weighted, 4)
