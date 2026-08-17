# 场景 B 命令输出记录

## 1. 环境信息

```
验证模式: 接口等效验证（bundle port 8030/8031）
Bundle SHA-256: 15C78B1E235F91FAF0110876941AC7B4A14E4F50AEA8B9E0A05EF06A94EA1AA8
桌面库: %APPDATA%\product-parliament\data\product_parliament.sqlite3
API Key: sk-...da36（masked）
模型: deepseek-chat
```

## 2. 基线

```
history_records_total: 21
type_breakdown:
  coding_prompt: 2, idea: 4, idea_asset: 3, product_decision: 6
  product_memory: 1, release_review: 1, review: 1, task: 2, test_checklist: 1
product_memory_count: 1
MEMORY_ITEMS_ACTIVE: 1
MEMORY_CONTEXT_LEN: 303 chars
DB_SHA256: a4a6c5bf748017b553bba569b2bbe7fab704a14a6cd332d11756dca083527684
NO_RESIDUAL_BEFORE: true
```

## 3. Bundle 启动（port 8030）

```
BUNDLE_PID: 40532
HEALTH: ok
HISTORY_BEFORE: 21
MEMORY_ITEMS_BEFORE: 1
MEMORY_CONTEXT_LEN_BEFORE: 461（终端显示，含已有条目）
```

注：实际脚本执行时 context_markdown 为 303 字符（不含 pinned item 详情），GET 查询返回 461 是因为 API 已包含了即将显示的条目。

## 4. 生成 1（Memory 前）

```
POST /api/v1/product-parliament/idea-to-spec
idea: "做一个发布前检查工具，帮助我在上线前确认功能、数据、回滚和风险。"
product_memory: (303 chars，原有 context)

STATUS: success
PRD_LEN: 2468 chars
NEXT_ACTION: 建议继续生成开发任务
历史写入: +2（idea + product_decision）
```

## 5. Memory 创建

```
POST /api/v1/product-parliament/product-memory
title: 目标用户偏好：独立开发者需要可执行清单
category: product_positioning
pinned: true

id: 0ffedbb8  status: active
MEMORY_CONTEXT_LEN_AFTER: 461 chars
MEMORY_ITEMS: 2
NEW_MEMORY_IN_CONTEXT: True
历史写入: +1（product_memory 0ffedbb8）
```

## 6. 生成 2（Memory 后）

```
POST /api/v1/product-parliament/idea-to-spec
idea: "做一个发布前检查工具，帮助我在上线前确认功能、数据、回滚和风险。"
product_memory: (461 chars，包含新 Memory 条目)

STATUS: success
PRD_LEN: 1684 chars
NEXT_ACTION: 建议继续生成开发任务
历史写入: +2（idea + product_decision）
```

## 7. DIFF 检查

```
[+] 独立开发者: before=False after=True  ← Memory 影响
[=] 本地优先: before=False after=False
[=] 可执行: before=False after=False
[=] 验收标准: before=True after=True
[=] 风险: before=True after=True
[=] 回滚: before=True after=True
[=] 少配置: before=False after=False
[+] 离线: before=False after=True  ← Memory 影响
```

## 8. Bundle 停止后

```
HISTORY_AFTER_GENERATION: 26
  product_decision | 174e9110 | generated
  idea | 4dc0fa90 | generated
  product_memory | 0ffedbb8 | active
  product_decision | 6f019ee8 | generated
  idea | 921ea229 | generated
MEMORY_ITEMS_AFTER: 2
NO_RESIDUAL_AFTER_STOP: true
```

## 9. 重启验证（bundle port 8031）

```
RESTART_HEALTH: ok
HISTORY_AFTER_RESTART: 26（一致）
MEMORY_ITEMS_AFTER_RESTART: 2
MEMORY_CONTEXT_LEN_AFTER_RESTART: 807 chars
TARGET_MEMORY_PERSISTED: True
NO_RESIDUAL_AFTER_RESTART: true
```

## 10. 安全

```
KEY_SAFE: backend-stderr.log
KEY_SAFE: backend-stdout.log
DB_SHA256_FINAL: 5322303faae6e529640a73e6b2279a472b7fd38e2755a6b3cfaf18ac495be5b5
```
