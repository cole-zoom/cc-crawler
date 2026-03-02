#!/usr/bin/env python3
"""
Layer 1 — Fetch all Common Crawl crawl IDs since START_YEAR.

Pulls the master list from collinfo.json, filters by year, and writes
a sorted list to data/crawl_ids.json.  Idempotent — safe to re-run.
"""

import json
import re
import sys

import requests

from config import COLLINFO_URL, CRAWL_IDS_FILE, DATA_DIR, START_YEAR

# Pattern to extract the year from a crawl ID like "CC-MAIN-2024-10"
_YEAR_RE = re.compile(r"CC-MAIN-(\d{4})")


def fetch_crawl_ids() -> list[str]:
    """Return crawl IDs from collinfo.json filtered to >= START_YEAR."""
    print(f"Fetching crawl index from {COLLINFO_URL} …")
    resp = requests.get(COLLINFO_URL, timeout=30)
    resp.raise_for_status()

    entries = resp.json()
    crawl_ids: list[str] = []

    for entry in entries:
        cid = entry.get("id", "")
        m = _YEAR_RE.search(cid)
        if m and int(m.group(1)) >= START_YEAR:
            crawl_ids.append(cid)

    # Sort chronologically (the ID format is naturally sortable)
    crawl_ids.sort()
    return crawl_ids


def main(limit: int | None = None) -> None:
    """
    Fetch crawl IDs and write to disk.

    Args:
        limit: If set, keep only the latest N crawls from the full list.
               Useful for focused/recent test runs. None = all crawls.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    crawl_ids = fetch_crawl_ids()
    if not crawl_ids:
        print("ERROR: No crawl IDs matched the filter. Check START_YEAR.", file=sys.stderr)
        sys.exit(1)

    if limit and limit < len(crawl_ids):
        # Keep the latest N crawls (list is sorted ascending).
        crawl_ids = crawl_ids[-limit:]
        print(f"Limiting to {len(crawl_ids)} latest crawls")

    CRAWL_IDS_FILE.write_text(json.dumps(crawl_ids, indent=2) + "\n")
    print(f"Wrote {len(crawl_ids)} crawl IDs to {CRAWL_IDS_FILE}")


if __name__ == "__main__":
    main()
