# CC-Crawler TODO

- [x] Project skeleton: requirements.txt, .gitignore, config.py, data/ dirs
- [x] Implement fetch_crawl_ids.py (Layer 1)
- [x] Implement generate_manifest.py (Layer 2)
- [x] Implement scan.py (Layer 3)
- [x] Implement deduplicate.py
- [x] End-to-end test with a single crawl (CC-MAIN-2026-04, 3 WET files → 9 matches → 8 after dedup)

## Running the full pipeline

```bash
# 1. Fetch all crawl IDs (already done, 117 crawls in data/crawl_ids.json)
python3 fetch_crawl_ids.py

# 2. Generate manifest for all crawls (network-heavy, ~117 requests)
python3 generate_manifest.py

# 3. Scan all WET files in parallel (the big one — days/weeks)
python3 scan.py

# 4. Deduplicate results
python3 deduplicate.py
```
