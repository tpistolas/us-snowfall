"""One-command local launcher & refresh API server for the US Snowfall interactive web map."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import socket
import socketserver
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from us_snowfall.config import CACHE_DIR, DATA_DIR, SITE_DIR  # noqa: E402
from us_snowfall.pipeline import run_build  # noqa: E402

_refresh_lock = threading.Lock()
_refresh_state: dict[str, Any] = {
    "running": False,
    "started_at": None,
    "finished_at": None,
    "last_error": None,
}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_generated_at() -> str | None:
    meta_file = DATA_DIR / "metadata.json"
    if not meta_file.exists():
        return None
    try:
        data = json.loads(meta_file.read_text(encoding="utf-8"))
        return data.get("generated_at")
    except Exception:
        return None


def _get_status_payload() -> dict[str, Any]:
    with _refresh_lock:
        snap = dict(_refresh_state)
    snap["can_refresh"] = True
    snap["generated_at"] = _read_generated_at()
    return snap


def _start_background_refresh(builder=None) -> tuple[bool, dict[str, Any]]:
    """Start run_build in a daemon thread if one is not already running."""
    build_fn = builder or run_build
    with _refresh_lock:
        if _refresh_state["running"]:
            snap = dict(_refresh_state)
            snap["can_refresh"] = True
            snap["generated_at"] = _read_generated_at()
            return False, snap
        _refresh_state["running"] = True
        _refresh_state["started_at"] = _utcnow_iso()
        _refresh_state["last_error"] = None
        snap = dict(_refresh_state)

    def _worker() -> None:
        log_handle = None
        orig_out, orig_err = sys.stdout, sys.stderr
        try:
            if sys.stdout is None or sys.stderr is None:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                log_path = CACHE_DIR / "last_auto_refresh.log"
                log_handle = log_path.open("w", encoding="utf-8", buffering=1)
                sys.stdout = log_handle
                sys.stderr = log_handle
                print(f"=== In-app refresh started at {_utcnow_iso()} ===")
            build_fn(include_snapshots=True)
            if log_handle is not None:
                print(f"=== In-app refresh succeeded at {_utcnow_iso()} ===")
        except Exception as exc:
            err_msg = str(exc) or type(exc).__name__
            if log_handle is not None:
                import traceback

                traceback.print_exc()
            with _refresh_lock:
                _refresh_state["last_error"] = err_msg
        finally:
            if log_handle is not None:
                sys.stdout = orig_out
                sys.stderr = orig_err
                log_handle.close()
            with _refresh_lock:
                _refresh_state["running"] = False
                _refresh_state["finished_at"] = _utcnow_iso()

    thread = threading.Thread(target=_worker, name="us-snowfall-refresh", daemon=True)
    thread.start()

    snap["can_refresh"] = True
    snap["generated_at"] = _read_generated_at()
    return True, snap


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("X-US-Snowfall", "1")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/status":
            self._send_json(200, _get_status_payload())
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/refresh":
            started, snap = _start_background_refresh()
            snap["status"] = "started" if started else "already_running"
            self._send_json(202, snap)
            return
        self._send_json(404, {"error": "Not found"})

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


def _find_running_server(preferred: int = 8000) -> int | None:
    for port in range(preferred, preferred + 6):
        url = f"http://127.0.0.1:{port}/data/metadata.json"
        try:
            with urllib.request.urlopen(url, timeout=0.35) as resp:
                if resp.status == 200 and resp.headers.get("X-US-Snowfall") == "1":
                    return port
        except Exception:
            continue
    return None


def _find_free_port(preferred: int = 8000) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def _open_browser_url(port: int) -> str:
    return f"http://127.0.0.1:{port}/?v={int(time.time())}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run US Snowfall map locally.")
    parser.add_argument("--refresh", action="store_true", help="Refresh live data before opening.")
    parser.add_argument("--port", type=int, default=8000, help="Local port (default: 8000).")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser.")
    parser.add_argument(
        "--launch",
        action="store_true",
        help="Background single-instance mode (reuses running server if already active).",
    )
    parser.add_argument(
        "--serve-only",
        action="store_true",
        help="Silent single-instance server mode without opening a browser (for login auto-start).",
    )
    args = parser.parse_args()

    single_instance = args.launch or args.serve_only
    no_browser = args.no_browser or args.serve_only

    meta_file = DATA_DIR / "metadata.json"
    if args.refresh or not meta_file.exists():
        run_build(include_snapshots=True)

    if single_instance:
        existing_port = _find_running_server(args.port)
        if existing_port is not None:
            if not no_browser:
                webbrowser.open(_open_browser_url(existing_port))
            return 0

    port = _find_free_port(args.port)
    handler = functools.partial(_QuietHandler, directory=str(SITE_DIR))
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True

    with socketserver.ThreadingTCPServer(("127.0.0.1", port), handler) as httpd:
        bound_port = httpd.server_address[1]
        url = _open_browser_url(bound_port) if single_instance else f"http://127.0.0.1:{bound_port}/"
        if not single_instance:
            print(f"\nUS Snowfall map running at: {url}")
            print("Press Ctrl+C to stop the local server.\n")
        if not no_browser:
            threading.Timer(0.35, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            if not single_instance:
                print("\nStopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
