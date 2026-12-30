# Finora

Your Personal Digital Accountant — local-first accounting and Indian ITR preparation for macOS.

See [progress](PROGRESS.md), [implementation plan](IMPLEMENTATION_PLAN.md), [architecture](ARCHITECTURE.md) and [security](SECURITY.md).

## Run on macOS

From the project root, with Node 24 (directly or through NVM), uv, make and a working macOS login Keychain:

    make setup
    make doctor
    make start

Open [Finora on this Mac](http://127.0.0.1:3100/). Use the numeric address, not localhost. Stop with Ctrl+C in the server terminal. After initial setup, only **make start** is needed. Run **make build** after frontend changes, then restart. Setup requires internet to fetch packages. The running application does not. Native SQLCipher is bundled in the project's macOS Python wheel; no separate database server is required.

Running `make start` again prints the existing URL and exits successfully without restarting Finora. To restart after changes, stop the original process in its terminal (or terminate the **Start Finora** VS Code task) first. If the port is busy but Finora cannot be verified, check the original terminal and identify the listener with `lsof -nP -iTCP:3100 -sTCP:LISTEN`.

The first launch asks for an individual profile, optional income sources and a password of at least 12 characters. Security setup creates the first encrypted database and applies migrations. No default password exists. PAN and date of birth can be left blank. The header switches years and saves your last choice. Residency and income sources belong to the selected year; name, date of birth, PAN, appearance and lock interval apply across years. Use Settings to change them. Leaving a saved PAN input empty preserves the current value.

Phase 1 provides the local foundation, not financial entry or tax estimates. No sample profile is loaded. See [testing](TESTING.md) for isolated tests.

## Recovery

Keep an independent encrypted backup and its passphrase in separate safe places. Stop the server first. Use an absolute path outside the repository to a new file in an existing directory, for example:

    make backup FILE="$HOME/Finora-backup.finora"

To restore on a Mac with Finora installed **before creating a profile**, stop the server and run:

    make restore FILE="$HOME/Finora-backup.finora"

Enter the backup passphrase and choose a new local password. Restore creates a new Keychain entry. It refuses to replace an existing profile; keep the original installation intact until recovery is verified. See [security and limitations](SECURITY.md).
