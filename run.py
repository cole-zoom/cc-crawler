#!/usr/bin/env python3
"""
Orchestrator — runs the full Common Crawl UWaterloo pipeline end-to-end.

Usage:
    python3 run.py                                      # All crawls, all files, 25 concurrent streams
    python3 run.py --crawls 5 --wet-limit 50            # Quick test: 5 crawls, 50 WET files
    python3 run.py --crawls 5 --concurrency 30          # 5 crawls, 30 concurrent streams
    python3 run.py --concurrency 30 --wet-limit 500     # All crawls, 30 streams, 500 files
"""

import argparse

import fetch_crawl_ids
import generate_manifest
import scan
import deduplicate


def main() -> None:
    parser = argparse.ArgumentParser(description="CC UWaterloo corpus builder")
    parser.add_argument(
        "--crawls", type=int, default=None,
        help="Limit to latest N crawls. Default: all.",
    )
    parser.add_argument(
        "--wet-limit", type=int, default=None,
        help="Max number of WET files to scan. Default: all.",
    )
    parser.add_argument(
        "--concurrency", type=int, default=None,
        help="Number of concurrent async WET streams. Default: 25.",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("STEP 1/4 — Fetching crawl IDs")
    print("=" * 60)
    fetch_crawl_ids.main(limit=args.crawls)

    print("\n" + "=" * 60)
    print("STEP 2/4 — Generating WET manifest")
    print("=" * 60)
    generate_manifest.main()

    print("\n" + "=" * 60)
    print("STEP 3/4 — Scanning WET files")
    print("=" * 60)
    scan.main(concurrency=args.concurrency, wet_limit=args.wet_limit)

    print("\n" + "=" * 60)
    print("STEP 4/4 — Deduplicating results")
    print("=" * 60)
    deduplicate.main()

    print("\n" + "=" * 60)
    print("DONE — Corpus written to data/corpus.jsonl")
    print("=" * 60)


if __name__ == "__main__":
    main()
