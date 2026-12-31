"""Isolated browser tests only. Never connect to a production profile or Keychain."""

import os
import sys
import tempfile
from pathlib import Path

from app import main
from tests.support import MemoryStore

if __name__ == "__main__":
    os.umask(0o077)
    if os.getenv("FINORA_TEST_BUILD"):
        main.STATIC = Path(os.environ["FINORA_TEST_BUILD"]).resolve()
    with tempfile.TemporaryDirectory() as directory:
        workspace = main.Workspace(Path(directory), MemoryStore())
        main.serve(workspace, int(sys.argv[1]) if len(sys.argv) > 1 else 3101)
