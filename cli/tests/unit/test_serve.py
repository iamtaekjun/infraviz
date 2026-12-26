"""`infraviz serve` binds to loopback only and serves the snapshot at /snapshot.json."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from infraviz.serve import BIND, make_server


def test_serves_viewer_and_snapshot(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<title>infraviz</title>")
    body = json.dumps({"schema_version": "2.0"}).encode()
    server = make_server(body, tmp_path, 0)
    assert server.server_address[0] == BIND == "127.0.0.1"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        with urllib.request.urlopen(f"{base}/") as r:
            assert b"infraviz" in r.read()
        with urllib.request.urlopen(f"{base}/snapshot.json") as r:
            assert r.headers["Content-Type"] == "application/json"
            assert json.loads(r.read())["schema_version"] == "2.0"
    finally:
        server.shutdown()
        server.server_close()
