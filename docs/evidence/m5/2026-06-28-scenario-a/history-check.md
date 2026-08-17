# 场景 A 历史记录变化

## 验证方式

使用 bundle（port 8020/8021）指向真实桌面库，通过 HTTP API 查询。

---

## 历史记录阶段对比

| 阶段 | history_records | 变化 | 新增类型 |
|------|----------------|------|---------|
| 场景 A 开始前（桌面库基线） | 15 | — | — |
| idea-to-spec 第 1 次（之前场景 C 留下） | 17 | +2 | idea, product_decision |
| idea-to-spec 第 2 次（场景 A PRD） | 19 | +2 | idea, product_decision |
| spec-to-tasks（5 个任务） | 20 | +1 | task（第1条，包含5个任务） |
| task-to-coding-prompt（任务 1） | 21 | +1 | coding_prompt |
| 重启后 | 21 | 无变化 | 跨重启持久化 ✓ |

---

## 重启后类型分布

```
coding_prompt: 2
idea: 4
idea_asset: 3
product_decision: 6
product_memory: 1
release_review: 1
review: 1
task: 2
test_checklist: 1
总计: 21
```

---

## 关键记录 ID

| 类型 | ID（前8位） | 状态 |
|------|------------|------|
| coding_prompt | be2f464c | generated |
| task | 3caae2dc | todo |
| product_decision | 3053ebe7 | generated |
| idea | a0aae748 | generated |

---

## DB SHA-256

| 时间点 | SHA-256（前16位） |
|--------|-----------------|
| 场景 A 开始前 | CFC2B8F6... |
| 场景 A 完成后 | A4A6C5BF... |
| 重启后 | A4A6C5BF...（一致） |

---

## 注意

- spec-to-tasks 返回 5 个任务对象，但后端只写入 1 条 `task` 类型历史记录（包含所有任务的结构化数据），这是正常行为
- 所有历史记录跨重启持久化通过
