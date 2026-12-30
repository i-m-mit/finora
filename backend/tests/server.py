"""Playwright-only loopback server; no connection to the user's Keychain or profile."""

import os
import tempfile
from pathlib import Path

from app.main import serve
from app.storage import Workspace
from tests.support import MemoryStore

if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as directory:
        workspace = Workspace(Path(directory), MemoryStore())
        serve(workspace, 3101)
