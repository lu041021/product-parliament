import json, urllib.request, urllib.error

body = json.dumps({
    "feature_name": "Product Parliament 每日工作日志功能",
    "completed_work": "完成了 idea-to-spec、spec-to-tasks 两个核心 API 端点的真实 LLM 调用验证；DB 写入 idea、task、product_decision 共 3 条记录；配置了 DeepSeek API 并验证 .env 加载正常。",
    "pending_work": "task-to-coding-prompt、review-code-change、test-checklist、release-review 端点的闭环验证；前端页面实现。",
    "known_issues": "PowerShell 下中文乱码（GBK/UTF-8 编码问题），不影响数据存储；idea-to-spec 返回的 type 是 idea 而非 idea_asset，状态流转路由需注意区分。",
    "next_suggestions": "将 M5 闭环验证的 3 条完整链路证据存入 Product Memory，作为下阶段开发的上下文基础。",
    "qa_checklist": "LLM API 调用成功；DB 写入正常；check_db.py 输出可复核；.env 加载验证通过。",
    "review_summary": "M5 验证进行中，真实 LLM 链路已通，DB 持久化正常，API key 配置完成。"
}).encode("utf-8")

req = urllib.request.Request(
    "http://localhost:8000/api/v1/product-parliament/release-review",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print("=== release review ===")
        print(json.dumps(data, ensure_ascii=False, indent=2)[:2000])
        with open("scripts/release_review_result.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("\nSaved to scripts/release_review_result.json")
except urllib.error.HTTPError as e:
    print("HTTP Error:", e.code, e.read().decode())
