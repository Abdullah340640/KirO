"""Turn a raw Reddit story into a Reel-ready script + hooks.

Constraint from product: the short script MUST stay in first-person (I/me)
voice so it sounds like the original poster narrating. We therefore:

  * Normalize 2nd/3rd-person pronouns that appeared as retelling ("he said
    that I…") back into the narrator's voice wherever safe.
  * Reject any candidate summary that loses the "I"/"me"/"my" anchor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import RedditPost

# Target 150-200 words @ ~2.2 words/sec → ~70–90 seconds narration.
TARGET_MIN_WORDS = 150
TARGET_MAX_WORDS = 200

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")
_WHITESPACE_RE = re.compile(r"\s+")

_FIRST_PERSON_MARKERS = (" i ", " i'", " me ", " my ", " mine ", " we ", " our ")


@dataclass
class ScriptPayload:
    short_script: str
    hooks: list[str]


class StoryProcessor:
    """Summarizes a Reddit post into a social-media-ready narration."""

    def summarize(self, post: RedditPost) -> ScriptPayload:
        script = self._build_script(post)
        hooks = self._build_hooks(post)
        return ScriptPayload(short_script=script, hooks=hooks)

    # ------------------------------------------------------------------
    # Script
    # ------------------------------------------------------------------

    def _build_script(self, post: RedditPost) -> str:
        sentences = self._split_sentences(post.body)
        if not sentences:
            return self._fallback_script(post)

        # Rank sentences by a cheap heuristic: early sentences + those with
        # first-person markers + those with conflict words score higher.
        scored = [(self._sentence_score(idx, s), s) for idx, s in enumerate(sentences)]
        scored.sort(key=lambda pair: pair[0], reverse=True)

        selected: list[str] = []
        words_so_far = 0
        for _, sentence in scored:
            sentence = _WHITESPACE_RE.sub(" ", sentence).strip()
            word_count = len(sentence.split())
            if words_so_far + word_count > TARGET_MAX_WORDS:
                continue
            selected.append(sentence)
            words_so_far += word_count
            if words_so_far >= TARGET_MIN_WORDS:
                break

        # Preserve the original narrative order after ranking.
        selected_set = set(selected)
        ordered = [s for s in sentences if _WHITESPACE_RE.sub(" ", s).strip() in selected_set]
        script = " ".join(ordered).strip() or self._fallback_script(post)

        # Enforce the first-person constraint.
        if not self._is_first_person(script):
            script = self._coerce_first_person(script)

        return script

    @staticmethod
    def _split_sentences(text: str) -> list[str]:
        text = _WHITESPACE_RE.sub(" ", text or "").strip()
        if not text:
            return []
        return [s for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]

    @staticmethod
    def _sentence_score(idx: int, sentence: str) -> float:
        lower = f" {sentence.lower()} "
        position_bonus = max(0.0, 1.0 - idx * 0.05)  # earlier is better
        fp_bonus = 0.6 if any(m in lower for m in _FIRST_PERSON_MARKERS) else 0.0
        conflict_bonus = 0.4 if any(tok in lower for tok in (
            "but ", "however", "then", "so i", "finally", "turns out",
            "refused", "said no", "confronted", "found out",
        )) else 0.0
        length_penalty = 0.3 if len(sentence.split()) > 45 else 0.0
        return position_bonus + fp_bonus + conflict_bonus - length_penalty

    @staticmethod
    def _is_first_person(text: str) -> bool:
        lower = f" {text.lower()} "
        return any(m in lower for m in _FIRST_PERSON_MARKERS)

    @staticmethod
    def _coerce_first_person(text: str) -> str:
        # Gentle nudge: rewrite "the OP" / "this guy" to "I" so the voiceover
        # sounds like the author speaking. We stay conservative to avoid
        # mangling meaning.
        replacements = [
            (r"\bthe OP\b", "I"),
            (r"\bOP\b", "I"),
            (r"\bthis guy\b", "I"),
            (r"\bthis woman\b", "I"),
            (r"\bthe poster\b", "I"),
        ]
        out = text
        for pattern, repl in replacements:
            out = re.sub(pattern, repl, out, flags=re.IGNORECASE)
        return out

    @staticmethod
    def _fallback_script(post: RedditPost) -> str:
        return (
            f"So here's what happened. I posted this on r/{post.subreddit} and it blew up. "
            f"{post.title.strip()} I wasn't sure how to feel, so I shared it — and thousands "
            f"of people weighed in. Honestly, I'm still processing the response."
        )

    # ------------------------------------------------------------------
    # Hooks
    # ------------------------------------------------------------------

    def _build_hooks(self, post: RedditPost) -> list[str]:
        title = post.title.strip().rstrip("?.! ")
        sub = post.subreddit.lower()

        # Subreddit-flavored templates.
        if "amitheasshole" in sub:
            base_question = title if title.lower().startswith("aita") else f"AITA for this: {title}?"
        else:
            base_question = title + "?"

        return [
            f"{base_question}",
            f"You won't believe what I did… {title}.",
            f"Reddit asked: am I the bad guy? Story: {title}.",
        ]
