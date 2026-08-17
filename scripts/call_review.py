import json, urllib.request, urllib.error

body = json.dumps({
    "original_task": "建立 SQLite 数据库和 prd_records 表，字段：id (INTEGER PRIMARY KEY AUTOINCREMENT), title (TEXT NOT NULL), content (TEXT NOT NULL), created_at (TEXT DEFAULT CURRENT_TIMESTAMP)。数据库文件名 prd.db，首次运行时自动创建。",
    "acceptance_criteria": [
        "SQLite 数据库文件在项目根目录时自动创建",
        "prd_records 表包含 id, title, content, created_at 字段",
        "id 为自增主键",
        "created_at 默认值为当前时间戳"
    ],
    "diff_or_code": """
# backend/database.py
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "prd.db"

def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_connection() as conn:
        conn.execute(\"\"\"
            CREATE TABLE IF NOT EXISTS prd_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
        \"\"\")
        conn.commit()
"""
}).encode("utf-8")

req = urllib.request.Request(
    "http://localhost:8000/api/v1/product-parliament/review-code-change",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print(json.dumps(data, ensure_ascii=False, indent=2)[:3000])
        with open("scripts/review_result.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("\nSaved to scripts/review_result.json")
except urllib.error.HTTPError as e:
    print("HTTP Error:", e.code, e.read().decode())
