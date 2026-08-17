"""Read-only SQLite safety helper for desktop setup/migration.

Commands:
  check <db_path>            -> prints structured JSON to stdout, exit 0
  copy  <src_db> <dst_file>  -> safe copy via sqlite3 backup API, exit 0 on success

The "check" command opens the database in read-only URI mode and never creates
or mutates it. It reports a structured result so the caller can decide whether a
database is healthy enough to be replaced. A genuine probe crash exits non-zero.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys


def check(path: str) -> dict:
    result = {
        "exists": False,
        "readable": False,
        "integrity_ok": False,
        "schema_ok": False,
        "record_count": None,
        "error": None,
        "path": path,
    }

    if not os.path.exists(path):
        return result
    result["exists"] = True

    abs_path = os.path.abspath(path).replace("\\", "/")
    uri = f"file:{abs_path}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True)
    except Exception as exc:  # cannot even open read-only
        result["error"] = f"open failed: {exc}"
        return result

    try:
        result["readable"] = True

        integrity = con.execute("PRAGMA integrity_check").fetchone()
        if integrity and str(integrity[0]).lower() == "ok":
            result["integrity_ok"] = True
        else:
            result["error"] = f"integrity_check: {integrity[0] if integrity else 'no result'}"
            return result

        table = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='history_records'"
        ).fetchone()
        if not table:
            result["error"] = "history_records table missing"
            return result
        result["schema_ok"] = True

        count = con.execute("SELECT COUNT(*) FROM history_records").fetchone()
        result["record_count"] = int(count[0])
    except Exception as exc:
        result["error"] = f"check failed: {exc}"
    finally:
        con.close()

    return result


def copy_db(source: str, dest: str) -> None:
    abs_source = os.path.abspath(source).replace("\\", "/")
    src = sqlite3.connect(f"file:{abs_source}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(dest)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: _db_safe.py <check|copy> ...", file=sys.stderr)
        return 2

    command = argv[1]
    if command == "check":
        if len(argv) < 3:
            print("check requires <db_path>", file=sys.stderr)
            return 2
        print(json.dumps(check(argv[2])))
        return 0

    if command == "copy":
        if len(argv) < 4:
            print("copy requires <src_db> <dst_file>", file=sys.stderr)
            return 2
        copy_db(argv[2], argv[3])
        return 0

    print(f"unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except Exception as exc:  # genuine probe failure -> non-zero
        print(str(exc), file=sys.stderr)
        sys.exit(1)
