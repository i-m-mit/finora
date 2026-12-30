"""Exercise repeat starts without reading the user's workspace."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from app.main import HOST, serve
from app.storage import Workspace
from tests.support import MemoryStore


@pytest.mark.parametrize(
    ("health", "title", "running"),
    [
        (200, "Finora · Personal finance", True),
        (503, "Finora · Personal finance", False),
        (200, "Another app", False),
    ],
)
def test_busy_port(tmp_path, capsys, health, title, running):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            probe = self.path == "/health"
            self.send_response(health if probe else 200)
            self.end_headers()
            self.wfile.write(
                b'{"status":"ok"}' if probe else f"<title>{title}</title>".encode()
            )

    workspace = Workspace(tmp_path / "unused", MemoryStore())
    with HTTPServer((HOST, 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            port = server.server_port
            if running:
                serve(workspace, port)
                assert (
                    f"already running at http://{HOST}:{port}/"
                    in capsys.readouterr().out
                )
            else:
                with pytest.raises(SystemExit, match=f"Port {port} is busy"):
                    serve(workspace, port)
            assert not workspace.root.exists()
        finally:
            server.shutdown()
            thread.join()
