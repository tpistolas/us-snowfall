"""Unit tests for the local server status and background refresh API endpoints."""

from __future__ import annotations

import functools
import json
import socketserver
import sys
import threading
import time
import urllib.request
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import run as app_run  # noqa: E402


def _start_test_server(directory: Path):
    handler = functools.partial(app_run._QuietHandler, directory=str(directory))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def test_api_status_returns_headers_and_payload(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "metadata.json").write_text(
        json.dumps({"generated_at": "2026-12-30T12:00:00+00:00"}), encoding="utf-8"
    )

    with mock.patch.object(app_run, "DATA_DIR", data_dir):
        server, base = _start_test_server(tmp_path)
        try:
            with urllib.request.urlopen(f"{base}/api/status", timeout=5) as resp:
                assert resp.status == 200
                assert resp.headers.get("X-US-Snowfall") == "1"
                assert resp.headers.get("Cache-Control") == "no-store"
                body = json.loads(resp.read().decode("utf-8"))
                assert body["can_refresh"] is True
                assert body["generated_at"] == "2026-12-30T12:00:00+00:00"
                assert body["running"] is False
        finally:
            server.shutdown()
            server.server_close()


def test_api_refresh_prevents_overlap_and_completes(tmp_path: Path):
    release = threading.Event()
    calls: list[bool] = []

    def fake_build(include_snapshots: bool = True) -> dict:
        calls.append(include_snapshots)
        release.wait(timeout=3.0)
        return {}

    with mock.patch.object(app_run, "run_build", side_effect=fake_build):
        server, base = _start_test_server(tmp_path)
        try:
            req1 = urllib.request.Request(f"{base}/api/refresh", method="POST", data=b"")
            with urllib.request.urlopen(req1, timeout=5) as r1:
                assert r1.status == 202
                d1 = json.loads(r1.read().decode("utf-8"))
                assert d1["status"] == "started"
                assert d1["running"] is True

            # Second request while running should report already_running
            req2 = urllib.request.Request(f"{base}/api/refresh", method="POST", data=b"")
            with urllib.request.urlopen(req2, timeout=5) as r2:
                assert r2.status == 202
                d2 = json.loads(r2.read().decode("utf-8"))
                assert d2["status"] == "already_running"

            release.set()
            # Wait briefly for worker thread cleanup
            for _ in range(30):
                with urllib.request.urlopen(f"{base}/api/status", timeout=5) as rs:
                    st = json.loads(rs.read().decode("utf-8"))
                    if not st["running"]:
                        break
                time.sleep(0.05)

            assert st["running"] is False
            assert st["last_error"] is None
            assert len(calls) == 1
        finally:
            release.set()
            server.shutdown()
            server.server_close()
