#!/usr/bin/env python3
"""
Post-processing — Deduplicate the scanned results.

Reads all data/results/*.jsonl files and produces data/corpus.jsonl with
three dedup passes:

  Pass 1 — Exact content dedup:  group by SHA256 content_hash, keep first.
  Pass 2 — URL dedup:            group by URL, keep the latest crawl version.
  Pass 3 — Near-duplicate:       simhash within Hamming distance 3, keep first.
"""

import glob
import json
import sys
from collections import defaultdict

from simhash import Simhash
from tqdm import tqdm

from config import CORPUS_FILE, DATA_DIR, RESULTS_DIR


def _load_results() -> list[dict]:
    """Load all JSONL result files into a list of dicts."""
    docs: list[dict] = []
    pattern = str(RESULTS_DIR / "*.jsonl")
    files = sorted(glob.glob(pattern))

    if not files:
        print("No result files found in", RESULTS_DIR)
        return docs

    for path in tqdm(files, desc="Loading result files", unit="file"):
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if line:
                    docs.append(json.loads(line))

    print(f"Loaded {len(docs)} raw documents")
    return docs


def _pass1_exact_dedup(docs: list[dict]) -> list[dict]:
    """Remove exact duplicates by content_hash, keeping the first seen."""
    seen: set[str] = set()
    result: list[dict] = []

    for doc in docs:
        h = doc.get("content_hash", "")
        if h and h in seen:
            continue
        seen.add(h)
        result.append(doc)

    removed = len(docs) - len(result)
    print(f"Pass 1 (exact content dedup): {len(docs)} -> {len(result)} "
          f"({removed} removed)")
    return result


def _pass2_url_dedup(docs: list[dict]) -> list[dict]:
    """Keep only the latest crawl version for each URL."""
    by_url: dict[str, dict] = {}

    for doc in docs:
        url = doc.get("url", "")
        if not url:
            continue

        existing = by_url.get(url)
        if existing is None:
            by_url[url] = doc
        else:
            # Keep the later crawl (lexicographic compare works on CC IDs)
            if doc.get("crawl", "") > existing.get("crawl", ""):
                by_url[url] = doc

    result = list(by_url.values())
    removed = len(docs) - len(result)
    print(f"Pass 2 (URL dedup — keep latest): {len(docs)} -> {len(result)} "
          f"({removed} removed)")
    return result


def _pass3_near_dedup(docs: list[dict], distance: int = 3) -> list[dict]:
    """
    Remove near-duplicates using simhash.

    Uses a bucket-based approach: for each doc, compute simhash and check
    against existing hashes.  If any existing hash is within `distance`
    bits, treat as a duplicate and skip.

    For very large corpora this is O(n^2) in the worst case; a production
    system would use bit-sampling / LSH.  For the expected UWaterloo corpus
    size (<1M docs) this is fine.
    """
    kept: list[dict] = []
    hashes: list[int] = []

    for doc in tqdm(docs, desc="Pass 3 (near-dedup)", unit="doc"):
        text = doc.get("text", "")
        sh = Simhash(text).value

        is_dup = False
        for existing_hash in hashes:
            # Hamming distance = number of differing bits
            xor = sh ^ existing_hash
            if bin(xor).count("1") <= distance:
                is_dup = True
                break

        if not is_dup:
            kept.append(doc)
            hashes.append(sh)

    removed = len(docs) - len(kept)
    print(f"Pass 3 (near-dedup, d={distance}): {len(docs)} -> {len(kept)} "
          f"({removed} removed)")
    return kept


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    docs = _load_results()
    if not docs:
        print("Nothing to deduplicate.", file=sys.stderr)
        sys.exit(1)

    docs = _pass1_exact_dedup(docs)
    docs = _pass2_url_dedup(docs)
    docs = _pass3_near_dedup(docs)

    # Write final corpus
    with open(CORPUS_FILE, "w") as f:
        for doc in docs:
            f.write(json.dumps(doc) + "\n")

    print(f"\nFinal corpus: {len(docs)} documents written to {CORPUS_FILE}")


if __name__ == "__main__":
    main()
