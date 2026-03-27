#!/usr/bin/env python3
"""
Standalone resource / latency profiling for research write-ups (thesis, reports).

Measures wall time for one document through DocumentProcessor, optional RSS (psutil),
and on-disk sizes for ledger + FAISS index. Prints a Markdown table to stdout.

Does not change launch_app.py or API defaults. Optional: pip install psutil for RSS.

Example:
  python scripts/measure_resources.py --image path/to/invoice.jpg --warmup 1 --runs 3
  python scripts/measure_resources.py --image sample.png --no-embedding --no-financial --runs 5
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for r, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += (Path(r) / f).stat().st_size
            except OSError:
                continue
    return total


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    for u in ("KB", "MB", "GB"):
        n /= 1024.0
        if n < 1024.0:
            return f"{n:.2f} {u}"
    return f"{n / 1024.0:.2f} TB"


def _rss_bytes() -> Optional[int]:
    try:
        import psutil  # type: ignore

        return psutil.Process(os.getpid()).memory_info().rss
    except Exception:
        return None


def main() -> None:
    p = argparse.ArgumentParser(description="Measure pipeline latency and optional RSS / disk usage.")
    p.add_argument("--image", required=True, help="Path to an image file to process")
    p.add_argument("--warmup", type=int, default=0, help="Runs before timing (default 0)")
    p.add_argument("--runs", type=int, default=3, help="Timed runs (default 3)")
    p.add_argument("--no-embedding", action="store_true", help="Skip embedding step")
    p.add_argument("--no-financial", action="store_true", help="Skip financial / ledger analysis")
    args = p.parse_args()

    img = Path(args.image).resolve()
    if not img.is_file():
        print(f"Error: not a file: {img}", file=sys.stderr)
        sys.exit(1)

    os.chdir(ROOT)

    from pipeline.document_processor import DocumentProcessor

    proc = DocumentProcessor()

    rss0 = _rss_bytes()

    def one_run() -> float:
        t0 = time.perf_counter()
        proc.process_document(
            str(img),
            return_embedding=not args.no_embedding,
            return_classification=True,
            include_financial=not args.no_financial,
            persist_ledger=False,
        )
        return time.perf_counter() - t0

    for _ in range(max(0, args.warmup)):
        one_run()

    times: List[float] = []
    for _ in range(args.runs):
        times.append(one_run())

    rss1 = _rss_bytes()

    def pct(p: float) -> float:
        if not times:
            return float("nan")
        s = sorted(times)
        k = int(round((len(s) - 1) * p))
        return s[max(0, min(k, len(s) - 1))]

    ledger_dir = ROOT / "data" / "ledger"
    images_dir = ROOT / "data" / "ledger" / "images"
    faiss_path = ROOT / "retrieval" / "index.faiss"

    print()
    print("## Resource profile (simulated measurement)")
    print()
    print("| Metric | Value |")
    print("|--------|-------|")
    print(f"| Image | `{img}` |")
    print(f"| Warmup runs | {args.warmup} |")
    print(f"| Timed runs | {args.runs} |")
    print(f"| Embedding | {'off' if args.no_embedding else 'on'} |")
    print(f"| Financial layer | {'off' if args.no_financial else 'on'} |")
    print(f"| Time p50 (s) | {pct(0.5):.3f} |")
    print(f"| Time p95 (s) | {pct(0.95):.3f} |")
    print(f"| Time mean (s) | {statistics.mean(times):.3f} |")
    if rss0 is not None:
        print(f"| RSS before (approx) | {_fmt_bytes(rss0)} |")
    if rss1 is not None:
        print(f"| RSS after runs (approx) | {_fmt_bytes(rss1)} |")
    if rss0 is None:
        print("| RSS | install `psutil` for process memory |")
    print(f"| Disk `data/ledger/` | {_fmt_bytes(_dir_size_bytes(ledger_dir))} |")
    print(f"| Disk `data/ledger/images/` | {_fmt_bytes(_dir_size_bytes(images_dir))} |")
    print(f"| Disk `retrieval/index.faiss` | {_fmt_bytes(_dir_size_bytes(faiss_path))} |")
    print()


if __name__ == "__main__":
    main()
