import json, urllib.request, urllib.error, sqlite3
from pathlib import Path

_DB = Path(__file__).resolve().parents[1] / "backend" / "data" / "product_parliament.sqlite3"
if not _DB.exists():
    raise SystemExit(f"DB not found: {_DB}")

conn = sqlite3.connect(str(_DB))
c = conn.cursor()
c.execute("SELECT id FROM history_records WHERE type='release_review' ORDER BY created_at DESC LIMIT 1")
row = c.fetchone()
conn.close()

if not row:
    raise SystemExit("No release_review record found in DB — run call_release_review.py first")

release_review_id = row[0]
print("release_review_id:", release_review_id)

# Save to Product Memory via from-history
body = json.dumps({
    "history_record_id": release_review_id,
    "category": "decision",
    "pinned": True
}).encode("utf-8")

req = urllib.request.Request(
    "http://localhost:8000/api/v1/product-parliament/product-memory/from-history",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print("Memory item created:", data.get("id"))
        print(json.dumps(data, ensure_ascii=False, indent=2)[:1000])
except urllib.error.HTTPError as e:
    print("HTTP Error:", e.code, e.read().decode())
