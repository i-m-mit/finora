"""Offline backup or restore. Never accept secrets as arguments."""

import argparse
import os
from getpass import getpass
from pathlib import Path

from app.storage import HOME, Workspace, system_store


def confirmed(label: str) -> str:
    value = getpass(label)
    if value != getpass("Repeat to confirm: "):
        raise ValueError("Passwords differ")
    return value


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    workspace = Workspace(HOME, system_store())
    try:
        with workspace.exclusive():
            if args.action == "backup":
                blob = workspace.backup(
                    getpass("App password: "), confirmed("New backup passphrase: ")
                )
                with args.file.open("xb") as out:
                    out.write(blob)
            else:
                workspace.restore(
                    args.file.read_bytes(),
                    getpass("Backup passphrase: "),
                    confirmed("New app password: "),
                )
    except FileExistsError:
        raise SystemExit(
            "Destination exists. Finora never overwrites an existing profile or backup."
        ) from None
    except BlockingIOError:
        raise SystemExit("Stop Finora before running this command.") from None
    except Exception:
        raise SystemExit(
            "Operation failed. Check credentials, Keychain, file and destination."
        ) from None
    print("Completed successfully.")


if __name__ == "__main__":
    main()
