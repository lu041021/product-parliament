import sqlite3
from pathlib import Path

_DB = Path(__file__).resolve().parents[1] / "backend" / "data" / "product_parliament.sqlite3"
if not _DB.exists():
    raise SystemExit(f"DB not found: {_DB}")

conn = sqlite3.connect(str(_DB))
c = conn.cursor()
c.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [t[0] for t in c.fetchall()]
print("Tables:", tables)
for t in tables:
    c.execute(f"SELECT COUNT(*) FROM {t}")
    print(f"  {t}: {c.fetchone()[0]} rows")

if "history_records" in tables:
    c.execute("SELECT id, type, title, status, created_at FROM history_records ORDER BY created_at DESC LIMIT 10")
    print("\nLast 10 history records:")
    for row in c.fetchall():
        print(f"  {row}")

    c.execute("SELECT id, title, status, created_at FROM history_records WHERE type='product_memory' ORDER BY created_at DESC LIMIT 5")
    print("\nProduct memory items:")
    for row in c.fetchall():
        print(f"  {row}")

    c.execute("SELECT type, COUNT(*) FROM history_records GROUP BY type ORDER BY COUNT(*) DESC")
    print("\nRecords by type:")
    for row in c.fetchall():
        print(f"  {row[0]}: {row[1]}")

conn.close()
