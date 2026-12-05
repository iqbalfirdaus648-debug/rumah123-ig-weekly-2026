"""CLI: python -m ig_generator --provider gemini --posts 3"""
import argparse
import sys
from pathlib import Path

from .pipeline import run


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate this week's Rumah123 Instagram posts from property news.")
    ap.add_argument("--provider", default="gemini", choices=["gemini", "openai", "anthropic", "mock", "replay"])
    ap.add_argument("--posts", type=int, default=3, help="how many posts to generate (default 3)")
    ap.add_argument("--days", type=int, default=7, help="news window in days (default 7)")
    ap.add_argument("--feed-file", action="append", type=Path,
                    help="use a saved RSS file instead of fetching (repeatable); used by tests and --provider mock")
    ap.add_argument("--no-fulltext", action="store_true", help="don't try to download article bodies")
    ap.add_argument("--no-memory", action="store_true", help="allow stories already used in earlier weeks")
    ap.add_argument("--out", type=Path, default=None, help="output root (default ./outputs)")
    ap.add_argument("--replay-file", type=Path, help="recorded responses for --provider replay")
    a = ap.parse_args()
    if a.replay_file:
        import os
        os.environ["REPLAY_FILE"] = str(a.replay_file)

    kwargs = {}
    if a.out:
        kwargs["out_root"] = a.out
    try:
        run(provider=a.provider, k=a.posts, days=a.days, local_feeds=a.feed_file,
            remember=not a.no_memory, fulltext=not a.no_fulltext, **kwargs)
    except Exception as e:  # readable failure for cron logs
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
