"""One isolated, short-lived parser per operation. Never pass credentials on argv."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from threading import BoundedSemaphore

from app.finance.ledger import Row
from app.finance.schemas import Problem

SLOTS = BoundedSemaphore(2)
WORKER = Path(__file__).with_name("worker.py")
PROFILE = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(deny file-read-data (subpath (param "PROFILE")) (subpath (param "KEYS"))
  (subpath (param "SSH")) (subpath (param "ICLOUD")) (subpath (param "MAIL"))
  (subpath "/private/var/folders"))
"""


def extract(
    raw: bytes,
    filename: str,
    password: str = "",
    *,
    mode: str = "parse",
    page: int = 1,
    force: bool = False,
) -> Row:
    if not SLOTS.acquire(blocking=False):
        raise Problem("Two documents are already processing. Try again shortly.")
    try:
        command = [
            "/usr/bin/sandbox-exec",
            *[
                part
                for key, sub in [
                    ("PROFILE", "Library/Application Support/Finora"),
                    ("KEYS", "Library/Keychains"),
                    ("SSH", ".ssh"),
                    ("ICLOUD", "Library/Mobile Documents"),
                    ("MAIL", "Library/Mail"),
                ]
                for part in ("-D", f"{key}={Path.home() / sub}")
            ],
            "-p",
            PROFILE,
            sys.executable,
            "-IB",
            str(WORKER),
        ]
        payload = (
            json.dumps(
                {
                    "filename": filename,
                    "password": password,
                    "mode": mode,
                    "page": page,
                    "force": force,
                }
            ).encode()
            + b"\n"
            + raw
        )
        with subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd="/",
            start_new_session=True,
            env={
                "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                "OMP_THREAD_LIMIT": "1",
                "LC_ALL": "C",
            },
        ) as proc:
            try:
                output, _ = proc.communicate(payload, timeout=75)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
                raise Problem(
                    "Extraction timed out. Split the document and retry."
                ) from None
        if proc.returncode or len(output) > 40_000_000:
            raise Problem(
                "The isolated reader could not finish. Check the local runtime or split this file."
            )
        result: Row = json.loads(output)
        if "error" in result:
            raise Problem(result["error"])
        return result
    except (OSError, json.JSONDecodeError):
        raise Problem("The isolated document reader is unavailable.") from None
    finally:
        SLOTS.release()
