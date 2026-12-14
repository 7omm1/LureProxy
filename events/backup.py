"""Copy a LureProxy event database using SQLite's online backup API."""

import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time


def backup(source, destination):
    source_uri = source.resolve().as_uri() + "?mode=ro"
    deadline = time.monotonic() + 30

    def check_progress(status, remaining, total):
        if status != sqlite3.SQLITE_DONE and time.monotonic() >= deadline:
            raise TimeoutError("SQLite backup did not finish within 30 seconds")

    if os.path.lexists(destination):
        raise FileExistsError(f"destination already exists: {destination}")
    with TemporaryDirectory(prefix=".lureproxy-backup-", dir=destination.parent) as scratch:
        staged = Path(scratch) / "events.sqlite"
        staged.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(source_uri, uri=True, timeout=2)) as original:
            with closing(sqlite3.connect(staged)) as copy:
                original.backup(copy, pages=256, progress=check_progress, sleep=0.1)
                if copy.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
                    raise ValueError("could not create a standalone SQLite file")
                if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("backup failed SQLite quick_check")
                table = copy.execute(
                    "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'access_events'"
                ).fetchone()
                if table is None:
                    raise ValueError("source does not contain an access_events table")
        with staged.open("rb") as output:
            os.fsync(output.fileno())
        # Publish the checked file in one operation without replacing an existing path.
        os.link(staged, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        backup(args.source, args.destination)
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(f"Backup failed: {error}")
    print(f"SQLite copy verified: {args.destination}")


if __name__ == "__main__":
    main()
