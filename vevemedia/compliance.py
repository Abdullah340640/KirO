"""Reddit Responsible Builder Policy compliance helpers.

Everything in this module exists to keep VEVEMedia on the right side of:

  * Reddit Responsible Builder Policy (Nov 2025)
  * Reddit Data API Terms
  * Reddit Developer Terms
  * Reddit User Agreement / Public Content Policy

The rest of the codebase imports from here so policy logic lives in ONE
place and is easy to audit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# Policy principles we actively enforce in code.
# ---------------------------------------------------------------------------

RESPONSIBLE_BUILDER_PRINCIPLES: tuple[str, ...] = (
    "Register a single app and a single use case (no multi-account abuse).",
    "Respect documented rate limits and back off on 429 / Retry-After.",
    "Identify traffic with a descriptive, human-readable User-Agent.",
    "Do not persist content that the author or Reddit has removed.",
    "Do not process quarantined, age-gated, or locked content.",
    "Scrub personally identifiable information before re-publishing.",
    "Always attribute Reddit as the source and link back to the post.",
    "Cache only what is needed; never bulk-redistribute raw API payloads.",
)

REDDIT_ATTRIBUTION_NOTICE: str = (
    "Source: Reddit (reddit.com). Retrieved via the official Reddit Data API "
    "under the Reddit Responsible Builder Policy. All trademarks, usernames "
    "and content belong to their respective owners."
)

# ---------------------------------------------------------------------------
# User-Agent validation.
# Reddit's recommended format: <platform>:<app ID>:<version> (by /u/<username>)
# ---------------------------------------------------------------------------

_USER_AGENT_RE = re.compile(
    r"^[\w.\-]+:[\w.\-]+:[\w.\-]+\s+\(by\s+/u/[\w\-]+\)\s*$"
)


def validate_user_agent(user_agent: str) -> None:
    """Fail fast if the configured User-Agent does not match Reddit's recommended format.

    Raises:
        ValueError: when the string is empty or obviously non-compliant.
    """
    if not user_agent or not user_agent.strip():
        raise ValueError("REDDIT_USER_AGENT must not be empty.")

    if not _USER_AGENT_RE.match(user_agent.strip()):
        raise ValueError(
            "REDDIT_USER_AGENT does not match Reddit's recommended format.\n"
            "Expected: <platform>:<appID>:<version> (by /u/<username>)\n"
            "Example:  VEVEMedia-Scraper:com.vevemedia.reels:1.0 (by /u/your_username)\n"
            f"Got:      {user_agent!r}"
        )


# ---------------------------------------------------------------------------
# Content safety filter — never process what the author / Reddit took down.
# ---------------------------------------------------------------------------

_DELETED_MARKERS = {"[deleted]", "[removed]", "[ Removed by Reddit ]"}


@dataclass(frozen=True)
class RejectionReason:
    code: str
    detail: str


def _get(obj: Any, name: str, default: Any = None) -> Any:
    """Safely read an attribute from a PRAW submission or a plain dict."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def check_submission_compliance(submission: Any) -> RejectionReason | None:
    """Return ``None`` if the submission is safe to use, otherwise a reason.

    The caller should skip any submission for which this returns a reason.
    """
    # Removed / deleted by author or moderator.
    if _get(submission, "removed_by_category"):
        return RejectionReason("removed", f"removed_by_category={_get(submission, 'removed_by_category')}")

    selftext = (_get(submission, "selftext") or "").strip()
    if selftext in _DELETED_MARKERS:
        return RejectionReason("deleted_body", "selftext is a deletion marker")

    author = _get(submission, "author")
    author_name = getattr(author, "name", None) if author is not None else None
    if not author_name or author_name in _DELETED_MARKERS:
        return RejectionReason("deleted_author", "author is deleted")

    # Age-gated / NSFW.
    if _get(submission, "over_18"):
        return RejectionReason("nsfw", "over_18 flag set")

    # Quarantined subreddit.
    if _get(submission, "quarantine"):
        return RejectionReason("quarantine", "subreddit is quarantined")

    # Locked or archived — author can no longer delete; we still treat these
    # as stale content and skip to stay on the safe side.
    if _get(submission, "locked"):
        return RejectionReason("locked", "thread is locked")
    if _get(submission, "archived"):
        return RejectionReason("archived", "thread is archived")

    # Spoiler posts: still usable but flagged — do NOT reject.
    # Stickied posts are usually mod announcements; reject.
    if _get(submission, "stickied"):
        return RejectionReason("stickied", "mod-stickied post")

    # Must have a body — title-only posts are too thin for a 60-90s reel.
    if not selftext:
        return RejectionReason("no_body", "empty selftext")

    return None


# ---------------------------------------------------------------------------
# PII scrubbing — minimal but broad-brush; errs on the side of removing too much.
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3}[\s.-]?\d{4})")
_URL_RE = re.compile(r"https?://\S+")
_HANDLE_RE = re.compile(r"(?<![\w/])@[\w.-]+")
_REDDIT_USER_RE = re.compile(r"(?<![\w/])/?u/[\w-]+")


def scrub_pii(text: str) -> str:
    """Remove obvious PII and external links from a block of user-generated text."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[email]", text)
    cleaned = _URL_RE.sub("[link]", cleaned)
    cleaned = _PHONE_RE.sub("[phone]", cleaned)
    cleaned = _HANDLE_RE.sub("[handle]", cleaned)
    cleaned = _REDDIT_USER_RE.sub("[user]", cleaned)
    return cleaned


# ---------------------------------------------------------------------------
# Attribution builder.
# ---------------------------------------------------------------------------


def build_attribution(permalink: str) -> dict[str, str]:
    """Return the attribution block that MUST travel with every exported record."""
    url = permalink if permalink.startswith("http") else f"https://www.reddit.com{permalink}"
    return {
        "source": "reddit",
        "source_url": url,
        "notice": REDDIT_ATTRIBUTION_NOTICE,
    }


def summarize_compliance() -> str:
    """Human-readable bullet list of every principle we enforce (for logs / README)."""
    lines: Iterable[str] = (f"  - {p}" for p in RESPONSIBLE_BUILDER_PRINCIPLES)
    return "Reddit Responsible Builder Policy compliance:\n" + "\n".join(lines)
