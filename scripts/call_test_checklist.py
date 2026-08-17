import json, urllib.request, urllib.error

body = json.dumps({
    "feature_name": "SQLite 数据库初始化与 prd_records 表创建",
    "prd": "建立本地 SQLite 数据库，用于存储生成的 PRD 记录。",
    "tasks": "1. 创建 backend/database.py，初始化数据库连接；2. 创建 prd_records 表；3. 在应用启动时调用 init_db()",
    "change_summary": "新增 backend/database.py，实现数据库初始化和 prd_records 表创建逻辑。"
}).encode("utf-8")

req = urllib.request.Request(
    "http://localhost:8000/api/v1/product-parliament/test-checklist",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print(json.dumps(data, ensure_ascii=False, indent=2)[:3000])
        with open("scripts/test_checklist_result.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("\nSaved to scripts/test_checklist_result.json")
except urllib.error.HTTPError as e:
    print("HTTP Error:", e.code, e.read().decode())
