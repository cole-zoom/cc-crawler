"""
Shared configuration for the Common Crawl UWaterloo corpus builder.
All tunables live here.
"""

import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = DATA_DIR / "results"
CRAWL_IDS_FILE = DATA_DIR / "crawl_ids.json"
MANIFEST_FILE = DATA_DIR / "manifest.jsonl"
COMPLETED_FILE = DATA_DIR / "completed.txt"
CORPUS_FILE = DATA_DIR / "corpus.jsonl"

# ---------------------------------------------------------------------------
# Common Crawl endpoints
# ---------------------------------------------------------------------------
COLLINFO_URL = "https://index.commoncrawl.org/collinfo.json"
CC_BASE_URL = "https://data.commoncrawl.org/"

# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------
START_YEAR = 2013

# Regex for University of Waterloo mentions.
# Intentionally excludes bare "Waterloo" (city, battle, Iowa) and "UW"
# (University of Washington / Wisconsin).
WATERLOO_PATTERN = re.compile(
    r"University\s+of\s+Waterloo"
    r"|UWaterloo"
    r"|uwaterloo\.ca"
    r"|U\s+of\s+Waterloo"
    r"|Waterloo\s+Engineering"
    r"|Waterloo\s+Math",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Parallelism
# ---------------------------------------------------------------------------
CONCURRENCY = 25  # concurrent async WET streams per process

# ---------------------------------------------------------------------------
# Networking
# ---------------------------------------------------------------------------
CONNECT_TIMEOUT = 30   # seconds to establish the TCP/SSL connection
READ_TIMEOUT = 600     # seconds for the full download (WET files are ~200MB)
RETRY_ATTEMPTS = 3
RETRY_BACKOFF = 2      # seconds, doubled each attempt
