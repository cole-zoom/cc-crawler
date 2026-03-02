#!/usr/bin/env python3
"""
Interactive JSONL result viewer.

Default input:
    data/results/CC-MAIN-2013-20.jsonl
"""

import argparse
import curses
import json
import textwrap
from pathlib import Path


def _format_text_lines(text: str, width: int) -> list[str]:
    wrapped_lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            wrapped_lines.append("")
            continue
        wrapped_lines.extend(
            textwrap.wrap(
                line,
                width=width,
                replace_whitespace=False,
                drop_whitespace=False,
            )
        )
    return wrapped_lines


def _slice_docs(docs: list[dict], start: int, limit: int | None) -> list[dict]:
    start_idx = max(start - 1, 0)
    if limit is None:
        return docs[start_idx:]
    return docs[start_idx : start_idx + max(limit, 0)]


def _default_results_path() -> Path:
    """
    Choose a default results file from data/results.

    Preference:
      1) Highest crawl-id filename (CC-MAIN-YYYY-NN.jsonl)
      2) Most recently modified JSONL file
    """
    results_dir = Path("data/results")
    files = [p for p in results_dir.glob("*.jsonl") if p.is_file()]
    if not files:
        raise SystemExit("No JSONL files found in data/results")

    crawl_files = [p for p in files if p.stem.startswith("CC-MAIN-")]
    if crawl_files:
        # Lexicographic sort works for CC-MAIN-YYYY-NN format.
        return sorted(crawl_files, key=lambda p: p.stem)[-1]

    return max(files, key=lambda p: p.stat().st_mtime)


def _run_tui(stdscr: "curses._CursesWindow", docs: list[dict]) -> None:
    curses.curs_set(0)
    stdscr.keypad(True)
    curses.use_default_colors()

    doc_idx = 0
    scroll = 0

    while True:
        stdscr.erase()
        height, width = stdscr.getmaxyx()
        text_width = max(20, width - 2)

        doc = docs[doc_idx]
        header = [
            f"Document {doc_idx + 1}/{len(docs)}",
            f"URL: {doc.get('url', '')}",
            f"Crawl: {doc.get('crawl', '')}",
            f"Timestamp: {doc.get('timestamp', '')}",
            f"Content Hash: {doc.get('content_hash', '')}",
            "-" * text_width,
        ]

        body_lines = _format_text_lines(doc.get("text", ""), text_width)
        all_lines = header + body_lines

        view_height = max(1, height - 1)
        max_scroll = max(0, len(all_lines) - view_height)
        scroll = max(0, min(scroll, max_scroll))

        visible = all_lines[scroll : scroll + view_height]
        for row, line in enumerate(visible):
            # addnstr prevents writing past terminal width
            stdscr.addnstr(row, 0, line, width - 1)

        help_line = "←/→ docs  ↑/↓ scroll  PgUp/PgDn fast scroll  q quit"
        stdscr.addnstr(height - 1, 0, help_line, width - 1)
        stdscr.refresh()

        key = stdscr.getch()
        if key in (ord("q"), ord("Q")):
            return
        if key in (curses.KEY_LEFT, ord("h")):
            if doc_idx > 0:
                doc_idx -= 1
                scroll = 0
            continue
        if key in (curses.KEY_RIGHT, ord("l")):
            if doc_idx < len(docs) - 1:
                doc_idx += 1
                scroll = 0
            continue
        if key in (curses.KEY_UP, ord("k")):
            scroll = max(0, scroll - 1)
            continue
        if key in (curses.KEY_DOWN, ord("j")):
            scroll = min(max_scroll, scroll + 1)
            continue
        if key == curses.KEY_PPAGE:
            scroll = max(0, scroll - max(1, view_height // 2))
            continue
        if key == curses.KEY_NPAGE:
            scroll = min(max_scroll, scroll + max(1, view_height // 2))
            continue


def _run_plain(docs: list[dict]) -> None:
    for idx, doc in enumerate(docs, start=1):
        print("=" * 80)
        print(f"Document {idx}/{len(docs)}")
        print(f"URL: {doc.get('url', '')}")
        print(f"Crawl: {doc.get('crawl', '')}")
        print(f"Timestamp: {doc.get('timestamp', '')}")
        print(f"Content Hash: {doc.get('content_hash', '')}")
        print("-" * 80)
        print("\n".join(_format_text_lines(doc.get("text", ""), 78)))
        print("=" * 80)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="View result documents from a JSONL file."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to JSONL results file.",
    )
    parser.add_argument(
        "--crawl-id",
        type=str,
        default=None,
        help="Crawl ID shortcut (e.g. CC-MAIN-2026-04).",
    )
    parser.add_argument(
        "--start",
        type=int,
        default=1,
        help="1-indexed document number to start from.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of documents to print.",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Plain print mode (no interactive arrow-key viewer).",
    )
    args = parser.parse_args()

    if args.input and args.crawl_id:
        raise SystemExit("Use either --input or --crawl-id, not both.")

    if args.crawl_id:
        in_path = Path("data/results") / f"{args.crawl_id}.jsonl"
    elif args.input:
        in_path = args.input
    else:
        in_path = _default_results_path()
        print(f"Using latest results file: {in_path}")

    if not in_path.exists():
        raise SystemExit(f"File not found: {in_path}")

    with in_path.open("r") as f:
        docs = [json.loads(line) for line in f if line.strip()]

    if not docs:
        print("No documents found.")
        return

    docs = _slice_docs(docs, args.start, args.limit)
    if not docs:
        print("No documents in selected range.")
        return

    if args.plain:
        _run_plain(docs)
        return

    curses.wrapper(_run_tui, docs)


if __name__ == "__main__":
    main()
