"""`infraviz serve` (SPEC §5.7, §8.1): the packaged viewer plus /snapshot.json on 127.0.0.1 only."""

from __future__ import annotations

import functools
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any

BIND = "127.0.0.1"  # never configurable (SPEC §5.7)


def viewer_dir() -> Path | None:
    packaged = Path(str(resources.files("infraviz"))) / "_viewer"
    if (packaged / "index.html").is_file():
        return packaged
    checkout = Path(__file__).resolve().parents[3] / "viewer" / "dist"  # source checkout
    return checkout if (checkout / "index.html").is_file() else None


class _Handler(SimpleHTTPRequestHandler):
    snapshot: bytes = b""

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path.split("?", 1)[0] == "/snapshot.json":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(self.snapshot)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(self.snapshot)
            return
        super().do_GET()

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def make_server(snapshot: bytes, directory: Path, port: int) -> ThreadingHTTPServer:
    handler = type("Handler", (_Handler,), {"snapshot": snapshot})
    return ThreadingHTTPServer((BIND, port), functools.partial(handler, directory=str(directory)))


def run(
    snapshot: bytes, directory: Path, port: int, open_browser: bool, announce: Any = print
) -> None:
    server = make_server(snapshot, directory, port)
    url = f"http://{BIND}:{server.server_address[1]}/"
    announce(f"Serving the viewer at {url} (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
