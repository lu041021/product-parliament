# 场景 C 数据库记录数前后对比（完整版）

## 验证方式

- 自动化部分：`scripts/_check_desktop_db.py` + HTTP API 查询（bundle port 8002/8003）
- 所有操作使用真实桌面库：`%APPDATA%\product-parliament\data\product_parliament.sqlite3`
- verify:packaged 使用独立隔离临时目录（不影响真实数据）

---

## 阶段 1：自动化验证开始前（基线）

```
DB 路径: %APPDATA%\product-parliament\data\product_parliament.sqlite3
DB 大小: 155,648 bytes
DB SHA-256: 90E67D1076BF4BB6B38D96CE257142BE6FFAB3192D85E91BC273B584A3B22463

tables: ['history_records']
  history_records: 12 rows

history_records_by_type:
  coding_prompt: 1
  idea: 1
  idea_asset: 2
  product_decision: 3
  product_memory: 1
  release_review: 1
  review: 1
  task: 1
  test_checklist: 1
```

---

## 阶段 2：verify:packaged 后（隔离临时目录，真实库不变）

```
DB SHA-256: 90E67D1076BF4BB6B38D96CE257142BE6FFAB3192D85E91BC273B584A3B22463
DB_UNCHANGED: true
history_records: 12 rows（无变化，verify:packaged 使用独立 userData）
```

---

## 阶段 3：人工验证 — idea 创建 + LLM 调用（bundle port 8002）

### idea_asset 创建后

```
history_total: 13（+1 idea_asset cf9519e9）
新增: idea_asset | cf9519e9 | inbox
```

### idea-to-spec LLM 调用后

```
history_total: 15（+2：idea + product_decision）
新增记录:
  idea       | 369eecfb | generated  ← LLM 生成的 idea 记录
  product_decision | 90d497b7 | generated  ← 产品决策记录

prd_markdown_length: 2411 chars（真实 LLM 输出，非 mock）
next_action: 建议继续生成开发任务
```

### settings POST save 后

```
.env 变化: SHA-256 从 8F65FF33... → 0F2DE856...
原因: model=deepseek-chat / baseUrl=https://api.deepseek.com/v1 原子写入
      （值相同但触发了重写，属预期行为）
LLM_API_KEY: 保持原值，未被覆盖
history_records: 仍 15 rows（settings save 不写 DB）
```

---

## 阶段 4：bundle 停止后状态

```
DB SHA-256 FINAL: CFC2B8F62874A8BE60CD620DF3186E91D4CD5D7B0D2ACD62D56A2A4FD1C84BBE
DB_CHANGED: true（预期，新记录已写入）
无残留进程: true
```

---

## 阶段 5：重启验证（bundle port 8003）

```
health: ok
history_total_after_restart: 15（与停止前一致）
IDEA_PERSISTED: true  id=cf9519e9（idea_asset 跨重启存活）
product_decision_count: 4（LLM 生成记录跨重启存活）
settings_apiKeyConfigured: True
settings_apiKeyPreview: sk-...da36（masked，正确）
settings_model: deepseek-chat
NO_RESIDUAL_AFTER_RESTART: true
```

---

## 汇总对比

| 阶段 | history_records | DB SHA-256（前16位）| 说明 |
|------|----------------|-------------------|------|
| 基线 | 12 | 90E67D10... | 真实桌面库 |
| verify:packaged | 12 | 90E67D10... | 未变，隔离目录 |
| idea 创建后 | 13 | — | +1 idea_asset |
| LLM 调用后 | 15 | — | +2（idea+product_decision） |
| bundle 停止 | 15 | CFC2B8F6... | 写入完成 |
| 重启后 | 15 | CFC2B8F6... | 跨重启持久化✓ |

---

## 关于 product_memory_items 表

桌面库只有 `history_records` 表，Product Memory 以 `type=product_memory` 存储在其中（12 条中有 1 条）。dev 库有独立 `product_memory_items` 表，是历史 schema 差异。桌面版功能正常，不受影响。
