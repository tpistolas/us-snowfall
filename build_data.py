"""CLI entry point to refresh all US Snowfall data, contours, resorts, forecasts & PNG snapshots."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from us_snowfall.config import CACHE_DIR  # noqa: E402
from us_snowfall.pipeline import run_build  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Build US Snowfall map data and snapshots.")
    parser.add_argument(
        "--no-snapshots",
        action="store_true",
        help="Skip rendering static PNG snowfall snapshots.",
    )
    parser.add_argument(
        "--log-file",
        type=str,
        default=None,
        help="Write stdout/stderr to this log file (auto-enabled under pythonw.exe).",
    )
    args = parser.parse_args()

    log_handle = None
    log_path: Path | None = None
    if args.log_file:
        log_path = Path(args.log_file)
        if not log_path.is_absolute():
            log_path = ROOT_DIR / log_path
    elif sys.stdout is None or sys.stderr is None:
        log_path = CACHE_DIR / "last_auto_refresh.log"

    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_handle = log_path.open("w", encoding="utf-8", buffering=1)
        sys.stdout = log_handle
        sys.stderr = log_handle
        print(f"=== US Snowfall build started at {datetime.now(timezone.utc).isoformat()} ===")

    try:
        run_build(include_snapshots=not args.no_snapshots)
        if log_handle is not None:
            print(f"=== Build succeeded at {datetime.now(timezone.utc).isoformat()} ===")
        return 0
    except Exception:
        import traceback

        traceback.print_exc()
        return 1
    finally:
        if log_handle is not None:
            log_handle.close()


if __name__ == "__main__":
    raise SystemExit(main())
