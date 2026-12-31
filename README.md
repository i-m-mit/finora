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

## Using the ledger

For an upgrade, stop the old server before running `make setup` and `make start`. The first successful unlock takes an encrypted pre-upgrade snapshot and applies the ledger migration. No sample profile or financial records are installed. See [testing](TESTING.md) for isolated tests.

1. Add a **Bank account** or **Credit card**. Use the last four digits and the opening position immediately before the first transaction. Enter card debt as positive. Check the opening date and amount before saving: both are fixed. Manage edits metadata or archives the account without removing history.
2. Under **Transactions**, add a positive amount, direction and accounting treatment. Split amounts must add up exactly. Select or type categories. Open a row to inspect its source and balanced postings, correct it, or reverse it with a reason. Use **Status → Reversed** to find removed entries.
3. For statements, select **Import centre**, the account and header row, then **Read columns**. Check the mapping, preview all rows, resolve errors, recheck and confirm. Only identical files are blocked; check overlaps yourself. Review unclassified records and set the treatment yourself. See [supported formats and limits](DOCUMENT_PARSING.md).
4. Select a dashboard figure, category or month to inspect its matching ledger. Positions include openings and earlier years; annual flows do not. Card purchases count as expenses when classified, repayments do not. The bank side of a repayment is a cash outflow. Transfers require manual classification on each side. Income is not a tax calculation. No automatic matching or coverage checks are claimed.

## Recovery

Keep an independent encrypted backup and its passphrase in separate safe places. While unlocked, open **Settings → Encrypted backup**, re-enter the local password and choose a strong backup passphrase. Save the downloaded archive outside the project and synced folders. On an empty installation choose **Restore a Finora backup** on the first setup screen, select the archive, enter its passphrase and set a new local password. Unlock and check the restored records. This includes the original imported files, not just the visible transactions.

For offline operation or larger workspaces (database over 63 MB or archive over 64 MB), stop the server first. Use an absolute path outside the repository to a new file in an existing directory, for example:

    make backup FILE="$HOME/Finora-backup.finora"

To restore on a Mac with Finora installed **before creating a profile**, stop the server and run:

    make restore FILE="$HOME/Finora-backup.finora"

Enter the backup passphrase and choose a new local password. Restore creates a new Keychain entry. It refuses to replace an existing profile; keep the original installation intact until recovery is verified. See [security and limitations](SECURITY.md).
