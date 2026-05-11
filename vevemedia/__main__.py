"""CLI entry point: ``python -m vevemedia``."""

from __future__ import annotations

import logging
import sys

from .pipeline import run


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def main() -> int:
    _configure_logging()
    try:
        stories = run()
    except EnvironmentError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        logging.exception("Pipeline failed: %s", exc)
        return 1

    print(f"\nGenerated {len(stories)} story records.")
    for s in stories:
        print(f"  [{s.sentiment:14s}] score={s.virality_score:.2f}  {s.title[:80]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
