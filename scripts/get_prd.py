import sqlite3, json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_DB = _ROOT / "backend" / "data" / "product_parliament.sqlite3"
if not _DB.exists():
    raise SystemExit(f"DB not found: {_DB}")

conn = sqlite3.connect(str(_DB))
c = conn.cursor()
c.execute("SELECT id, type, title, generated_markdown FROM history_records WHERE type='idea' ORDER BY created_at DESC LIMIT 1")
row = c.fetchone()
conn.close()

if not row:
    raise SystemExit("No idea record found in DB — run idea-to-spec first")

print("id:", row[0])
print("type:", row[1])
print("title:", row[2])
prd = row[3]
print("prd length:", len(prd))
out = _ROOT / "scripts" / "prd_content.txt"
out.write_text(prd, encoding="utf-8")
print("prd saved to", out)
