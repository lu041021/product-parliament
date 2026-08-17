# 场景 B Memory 状态检查

## 验证前基线

```
history_records_total: 21
product_memory_count: 1（type=product_memory 记录）
DB_SHA256: a4a6c5bf748017b553bba569b2bbe7fab704a14a6cd332d11756dca083527684
MEMORY_ITEMS_ACTIVE: 1
MEMORY_CONTEXT_LEN: 303 字符
```

## Memory 创建

```
POST /api/v1/product-parliament/product-memory
title: 目标用户偏好：独立开发者需要可执行清单
category: product_positioning
content: 本产品主要服务独立开发者。输出应避免泛泛建议，优先给出可执行步骤、验收标准、
         风险提醒和回滚方案。用户偏好本地优先、少配置、可离线查看历史。
tags: ["dev-preference", "executable", "local-first"]
pinned: true

id: 0ffedbb8（前8位）
status: active
```

## Memory 注入验证

```
Memory 创建后：
  MEMORY_ITEMS_ACTIVE: 2
  MEMORY_CONTEXT_LEN: 461 字符（+158，包含新条目）
  NEW_MEMORY_IN_CONTEXT: True
```

## GET /product-memory context_markdown 包含内容

```
# Product Memory

## [product_positioning] Product Parliament 每天工作日志功能
（原有内容）

## [product_positioning] 目标用户偏好：独立开发者需要可执行清单
本产品主要服务独立开发者。输出应避免泛泛建议，优先给出可执行步骤、
验收标准、风险提醒和回滚方案。用户偏好本地优先、少配置、可离线查看历史。
```

## 历史记录变化

| 阶段 | 总数 | 新增类型 |
|------|------|---------|
| 基线 | 21 | — |
| 生成1（Memory 前）后 | 23 | idea + product_decision |
| 创建 Memory 后 | 24 | product_memory |
| 生成2（Memory 后）后 | 26 | idea + product_decision |

## 重启验证

```
重启后（bundle port 8031）：
  HISTORY_AFTER_RESTART: 26（一致）
  MEMORY_ITEMS_AFTER_RESTART: 2
  MEMORY_CONTEXT_LEN_AFTER_RESTART: 807 字符
  TARGET_MEMORY_PERSISTED: True
```

Memory 跨重启持久化通过。

## DB SHA-256

| 时间点 | SHA-256（前16位） |
|--------|-----------------|
| 基线 | a4a6c5bf... |
| 场景 B 完成后 | 5322303f... |
| 变化原因 | 预期（新增 idea×2 + product_decision×2 + product_memory×1） |
