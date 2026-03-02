#!/usr/bin/env python3
"""
Layer 2 — Generate a task manifest of all WET file paths.

For each crawl ID in data/crawl_ids.json, downloads wet.paths.gz,
decompresses it in memory, and appends one JSONL line per WET file
to data/manifest.jsonl.

Resumable: tracks which crawls have already been processed.
"""

import gzip
import io
import json
import sys
import time

import requests
from tqdm import tqdm

from config import (
    CC_BASE_URL,
    CONNECT_TIMEOUT,
    CRAWL_IDS_FILE,
    DATA_DIR,
    MANIFEST_FILE,
    RETRY_ATTEMPTS,
    RETRY_BACKOFF,
)


def _already_processed_crawls() -> set[str]:
    """Read manifest and return the set of crawl IDs already present."""
    seen: set[str] = set()
    if not MANIFEST_FILE.exists():
        return seen
    with open(MANIFEST_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                seen.add(json.loads(line)["crawl"])
    return seen


def _fetch_wet_paths(crawl_id: str) -> list[str]:
    """Download and decompress wet.paths.gz for a crawl, return path list."""
    url = f"{CC_BASE_URL}crawl-data/{crawl_id}/wet.paths.gz"
    last_exc: Exception | None = None

    for attempt in range(RETRY_ATTEMPTS):
        try:
            resp = requests.get(url, timeout=CONNECT_TIMEOUT)
            resp.raise_for_status()
            raw = gzip.decompress(resp.content)
            lines = raw.decode("utf-8").strip().splitlines()
            return [l.strip() for l in lines if l.strip()]
        except Exception as exc:
            last_exc = exc
            wait = RETRY_BACKOFF * (2 ** attempt)
            print(f"  Retry {attempt + 1}/{RETRY_ATTEMPTS} for {crawl_id} "
                  f"(waiting {wait}s): {exc}")
            time.sleep(wait)

    raise RuntimeError(
        f"Failed to fetch wet.paths.gz for {crawl_id} after "
        f"{RETRY_ATTEMPTS} attempts"
    ) from last_exc


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not CRAWL_IDS_FILE.exists():
        print("ERROR: Run fetch_crawl_ids.py first.", file=sys.stderr)
        sys.exit(1)

    crawl_ids: list[str] = json.loads(CRAWL_IDS_FILE.read_text())
    already_done = _already_processed_crawls()

    remaining = [c for c in crawl_ids if c not in already_done]
    if not remaining:
        print("All crawls already in manifest. Nothing to do.")
        return

    print(f"{len(remaining)} crawls to process "
          f"({len(already_done)} already done)")

    total_paths = 0
    with open(MANIFEST_FILE, "a") as out:
        for crawl_id in tqdm(remaining, desc="Crawls", unit="crawl"):
            paths = _fetch_wet_paths(crawl_id)
            for wet_path in paths:
                record = json.dumps({"crawl": crawl_id, "wet_path": wet_path})
                out.write(record + "\n")
            out.flush()
            total_paths += len(paths)

    print(f"Appended {total_paths} WET paths from {len(remaining)} crawls "
          f"to {MANIFEST_FILE}")


if __name__ == "__main__":
    main()
