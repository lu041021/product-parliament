import json, urllib.request, urllib.error, sqlite3
from pathlib import Path

_DB = Path(__file__).resolve().parents[1] / "backend" / "data" / "product_parliament.sqlite3"
if not _DB.exists():
    raise SystemExit(f"DB not found: {_DB}")

conn = sqlite3.connect(str(_DB))
c = conn.cursor()
c.execute("SELECT id, title, generated_markdown FROM history_records WHERE type='task' ORDER BY created_at LIMIT 1")
row = c.fetchone()
conn.close()

if not row:
    raise SystemExit("No task record found in DB — run spec-to-tasks first")

task_id, task_title, task_md = row
print(f"Task: {task_id} - {task_title}")

body = json.dumps({
    "task": task_md,
    "related_files": ["backend/database.py", "backend/models.py"]
}).encode("utf-8")

req = urllib.request.Request(
    "http://localhost:8000/api/v1/product-parliament/task-to-coding-prompt",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print("\n=== coding prompt ===")
        print(json.dumps(data, ensure_ascii=False, indent=2)[:2000])
        with open("scripts/coding_prompt_result.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("\nSaved to scripts/coding_prompt_result.json")
except urllib.error.HTTPError as e:
    print("HTTP Error:", e.code, e.read().decode())
