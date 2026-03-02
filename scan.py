#!/usr/bin/env python3
"""
Layer 3 — Async WET file scanner.

Reads data/manifest.jsonl, streams each WET file from Common Crawl via
aiohttp, pipes the response through os.pipe() to warcio's synchronous
ArchiveIterator running in a thread, scans every 'conversion' record
for Waterloo-related keywords, and writes matching documents to
data/results/{crawl_id}.jsonl.

Concurrency is controlled by an asyncio.BoundedSemaphore so that at
most N HTTP streams are active at once.  Backpressure is natural: if
warcio consumes slower than the download, the pipe buffer fills, the
executor-dispatched write blocks, and TCP flow-control slows the server.

Checkpoints completed WET paths in data/completed.txt so the job
is fully resumable.
"""

import asyncio
import hashlib
import json
import os
import ssl
import sys
from concurrent.futures import ThreadPoolExecutor

import aiohttp
import certifi
from tqdm import tqdm
from warcio.archiveiterator import ArchiveIterator

from config import (
    CC_BASE_URL,
    COMPLETED_FILE,
    CONCURRENCY,
    CONNECT_TIMEOUT,
    DATA_DIR,
    MANIFEST_FILE,
    READ_TIMEOUT,
    RESULTS_DIR,
    RETRY_ATTEMPTS,
    RETRY_BACKOFF,
    WATERLOO_PATTERN,
)

# ---------------------------------------------------------------------------
# Async helpers
# ---------------------------------------------------------------------------
_completed_lock = asyncio.Lock()
_write_locks: dict[str, asyncio.Lock] = {}


def _get_write_lock(crawl_id: str) -> asyncio.Lock:
    """Return (or create) the per-crawl async write lock."""
    if crawl_id not in _write_locks:
        _write_locks[crawl_id] = asyncio.Lock()
    return _write_locks[crawl_id]


def _load_completed() -> set[str]:
    """Load the set of already-processed WET paths."""
    if not COMPLETED_FILE.exists():
        return set()
    with open(COMPLETED_FILE, "r") as f:
        return {line.strip() for line in f if line.strip()}


async def _mark_completed(wet_path: str) -> None:
    """Append a WET path to the completed checkpoint file."""
    async with _completed_lock:
        with open(COMPLETED_FILE, "a") as f:
            f.write(wet_path + "\n")


# ---------------------------------------------------------------------------
# Core: pipe-streamed WET processing
# ---------------------------------------------------------------------------

def _consume_pipe(r_fd: int, crawl_id: str) -> list[dict]:
    """
    Synchronous — runs in a thread via asyncio.to_thread().
    Reads raw (gzip) bytes from the read-end of an os.pipe and feeds
    them to warcio's ArchiveIterator.  Returns matching documents.
    """
    results: list[dict] = []
    with os.fdopen(r_fd, "rb") as stream:
        try:
            for record in ArchiveIterator(stream):
                if record.rec_type != "conversion":
                    continue

                text = (
                    record.content_stream()
                    .read()
                    .decode("utf-8", errors="replace")
                )
                if not WATERLOO_PATTERN.search(text):
                    continue

                results.append(
                    {
                        "url": record.rec_headers.get_header("WARC-Target-URI") or "",
                        "crawl": crawl_id,
                        "timestamp": record.rec_headers.get_header("WARC-Date") or "",
                        "content_hash": hashlib.sha256(
                            text.encode("utf-8")
                        ).hexdigest(),
                        "text": text,
                    }
                )
        except Exception as exc:
            print(f"WARC parse error for {crawl_id}: {exc}")
    return results


async def _process_wet_file(
    session: aiohttp.ClientSession,
    sem: asyncio.BoundedSemaphore,
    warc_pool: ThreadPoolExecutor,
    crawl_id: str,
    wet_path: str,
) -> int:
    """
    Stream a single WET file, scan for keyword matches, write results.
    Returns the number of matching records found.

    Uses *warc_pool* (a dedicated ThreadPoolExecutor) for the blocking
    warcio consumer so it never competes with pipe-write dispatches on
    the default executor.
    """
    url = CC_BASE_URL + wet_path
    timeout = aiohttp.ClientTimeout(
        sock_connect=CONNECT_TIMEOUT, sock_read=READ_TIMEOUT
    )
    loop = asyncio.get_running_loop()

    async with sem:
        for attempt in range(RETRY_ATTEMPTS):
            feed_task: asyncio.Task | None = None
            try:
                async with session.get(url, timeout=timeout) as resp:
                    resp.raise_for_status()

                    _r_fd, _w_fd = os.pipe()

                    # _feed and _consume_pipe each take SOLE ownership of
                    # their fd via os.fdopen and always close it (even on
                    # error).  We must never os.close() these fds ourselves.
                    async def _feed(__w_fd: int = _w_fd) -> None:
                        """Pump aiohttp chunks into the write-end of the pipe."""
                        w_file = os.fdopen(__w_fd, "wb")
                        try:
                            async for chunk in resp.content.iter_chunked(1 << 16):
                                await loop.run_in_executor(
                                    None, w_file.write, chunk
                                )
                        except BrokenPipeError:
                            pass  # consumer closed early (e.g. parse error)
                        finally:
                            w_file.close()

                    feed_task = asyncio.create_task(_feed())
                    results = await loop.run_in_executor(
                        warc_pool, _consume_pipe, _r_fd, crawl_id
                    )
                    await feed_task

                    # Write results to per-crawl output file
                    if results:
                        out_path = RESULTS_DIR / f"{crawl_id}.jsonl"
                        lock = _get_write_lock(crawl_id)
                        async with lock:
                            with open(out_path, "a") as f:
                                for doc in results:
                                    f.write(json.dumps(doc) + "\n")

                    await _mark_completed(wet_path)
                    return len(results)

            except Exception as exc:
                # Ensure the feed task is cleaned up before retrying so
                # it doesn't keep writing to a stale pipe.
                if feed_task is not None and not feed_task.done():
                    feed_task.cancel()
                    try:
                        await feed_task
                    except (asyncio.CancelledError, Exception):
                        pass
                if attempt == RETRY_ATTEMPTS - 1:
                    print(f"SKIP {wet_path}: {exc}")
                    await _mark_completed(wet_path)
                    return 0
                await asyncio.sleep(RETRY_BACKOFF * (2 ** attempt))

    return 0  # unreachable, satisfies type checker


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def _run(concurrency: int, wet_limit: int | None) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not MANIFEST_FILE.exists():
        print("ERROR: Run generate_manifest.py first.", file=sys.stderr)
        sys.exit(1)

    # Load manifest
    tasks: list[tuple[str, str]] = []
    with open(MANIFEST_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            tasks.append((entry["crawl"], entry["wet_path"]))

    # Filter out already-completed
    completed = _load_completed()
    remaining = [(c, p) for c, p in tasks if p not in completed]

    # Apply wet_limit
    if wet_limit and wet_limit < len(remaining):
        remaining = remaining[:wet_limit]

    print(f"Total WET files in manifest: {len(tasks)}")
    print(f"Already completed: {len(completed)}")
    print(
        f"To process this run: {len(remaining)}"
        + (f" (limited to {wet_limit})" if wet_limit else "")
    )
    print(f"Concurrency: {concurrency}")

    if not remaining:
        print("Nothing to do — all WET files already scanned.")
        return

    # Populate queue
    queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
    for item in remaining:
        queue.put_nowait(item)

    sem = asyncio.BoundedSemaphore(concurrency)
    total_matches = 0

    ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    connector = aiohttp.TCPConnector(
        limit=concurrency, limit_per_host=concurrency, ssl=ssl_ctx
    )

    # Dedicated pool for blocking warcio consumers — sized to match
    # concurrency so every active stream gets a thread.  Pipe writes
    # go through the *default* executor and can never be starved.
    warc_pool = ThreadPoolExecutor(
        max_workers=concurrency, thread_name_prefix="warc"
    )

    async with aiohttp.ClientSession(
        connector=connector, auto_decompress=False
    ) as session:
        with tqdm(total=len(remaining), desc="WET files", unit="file") as pbar:

            async def _worker() -> None:
                nonlocal total_matches
                while True:
                    try:
                        crawl_id, wet_path = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        return
                    n = await _process_wet_file(
                        session, sem, warc_pool, crawl_id, wet_path
                    )
                    total_matches += n
                    pbar.update(1)
                    pbar.set_postfix(matches=total_matches)

            num_workers = concurrency * 2
            await asyncio.gather(
                *[_worker() for _ in range(num_workers)]
            )

    warc_pool.shutdown(wait=False)
    print(f"\nDone. Total matching documents: {total_matches}")


def main(concurrency: int | None = None, wet_limit: int | None = None) -> None:
    """
    Args:
        concurrency: Number of concurrent async WET streams.
                     Defaults to config.CONCURRENCY.
        wet_limit:   Max WET files to process (across all crawls). None = all.
    """
    num = concurrency or CONCURRENCY
    asyncio.run(_run(num, wet_limit))


if __name__ == "__main__":
    main()
