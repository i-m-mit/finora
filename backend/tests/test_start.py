"""Exercise repeat starts without reading the user's workspace."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from fastapi.testclient import TestClient

from app.main import HOST, LOCAL_NAME, create_app, serve
from app.storage import Workspace
from tests.support import MemoryStore
from tests.test_foundation import API, ORIGIN, SETUP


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
                    f"already running at http://{LOCAL_NAME}:{port}/"
                    in capsys.readouterr().out
                )
            else:
                with pytest.raises(SystemExit, match=f"Port {port} is busy"):
                    serve(workspace, port)
            assert not workspace.root.exists()
        finally:
            server.shutdown()
            thread.join()


def test_local_hostname_requires_exact_origin(tmp_path):
    named = f"http://{LOCAL_NAME}:3100"
    with TestClient(
        create_app(Workspace(tmp_path, MemoryStore())), base_url=named
    ) as c:
        assert c.get(API + "/profile").status_code == 401
        csrf = c.get(API + "/session").json()["csrf"]
        for bad_host in (
            "finora.localhost:3101",
            "finora.localhost.evil.test:3100",
            "localhost:3100",
            "finora.localhost",
            "evil.localhost:3100",
        ):
            assert c.get("/health", headers={"host": bad_host}).status_code == 403
        for host, origin in [
            (named, ORIGIN),
            (ORIGIN, named),
            (named, "https://finora.localhost:3100"),
        ]:
            assert (
                c.post(
                    host + API + "/setup",
                    json=SETUP,
                    headers={"origin": origin, "x-finora-csrf": csrf},
                ).status_code
                == 403
            )
        assert (
            c.post(API + "/setup", json=SETUP, headers={"origin": named}).status_code
            == 403
        )
        assert (
            c.post(
                API + "/setup", json=SETUP, headers={"x-finora-csrf": csrf}
            ).status_code
            == 403
        )
        assert (
            c.post(
                API + "/setup",
                json=SETUP,
                headers={"origin": named, "x-finora-csrf": csrf},
            ).status_code
            == 200
        )
        assert c.get(API + "/profile").status_code == 200
        assert c.get(ORIGIN + API + "/profile").status_code == 401
