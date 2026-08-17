# 交付闭环（Delivery Loop）

## 什么叫一次交付闭环

一次交付闭环是指围绕**一个任务**完成从开始编码到沉淀知识的完整过程：

```
任务 → 编码提示词 → 代码实现 → 代码审查 → 修复提示词（如有 must_fix）
    → 验收清单 → 复盘 → Memory + 任务标记完成 → 交付包
```

闭环的判断标准：
1. 任务状态已标记为 `done`
2. 审查通过（或 must_fix 已处理完）
3. 复盘结论已生成
4. 至少一条结论已沉淀到 Memory

---

## 任务状态含义

| 状态 | 含义 | 何时切换 |
|------|------|---------|
| `todo` | 待开始 | 任务拆解后默认状态 |
| `in_progress` | 进行中 | 开始编码时手动切换 |
| `blocked` | 被阻塞 | 遇到外部依赖、等待决策时标记 |
| `done` | 已完成 | 审查通过、复盘完成后标记 |

任务状态变化**持久化到 SQLite**，通过 `PATCH /history/{id}/status` 更新。

旧数据兼容：现有 `todo/in_progress/done` 状态不受影响，`blocked` 是新增合法值。

---

## 交付包包含什么

交付包（Delivery Package）优先从 `history_records` 的同一线程构建，支持刷新页面或重新打开项目后继续生成；没有可用历史 ID 时才使用当前表单内容作为 fallback。

包含以下部分（有内容则显示，无内容则省略）：

| 章节 | 来源 |
|------|------|
| PRD 摘要 | 线程中最新 `idea` 记录的前 6 行 |
| 当前任务 | 线程中最新 `task` 记录 |
| 验收标准 | `reviewAcceptanceCriteria` 文本框 |
| 编码提示词 | `taskCard.data.coding_prompt` |
| 审查结论 | `reviewCard.data.conclusion` |
| 必须修复 | `reviewCard.data.must_fix` |
| 测试清单 | `qaCard.data.qa_checklist` |
| 复盘结论 | `releaseCard.data.release_review` |
| 相关 Memory | 线程记录中保存的实际生成上下文 |

通过侧边栏「交付包」（Ctrl+5）进入，点击「生成交付包」即可汇总。

---

## 如何从审查进入修复

1. 在「执行」→「代码审查」中输入原始任务、验收标准和 diff/code，点击「执行审查」
2. 若审查未通过，`must_fix` 列表会以红色高亮展示
3. 点击「生成修复提示词」按钮（仅在有 must_fix 且审查未通过时出现）
4. 系统会自动组合：原始任务 + 验收标准 + diff 摘要 + must_fix → 结构化修复提示词
5. 点击「复制修复提示词」，粘贴到 Cursor/代码助手，完成修复
6. 修复完成后，更新 diff，重新运行审查直到通过

修复提示词格式：
```
# 修复任务
## 原始任务
## 验收标准
## 代码变更摘要
## 必须修复的问题
## 输出要求（指导 AI 给出具体修改方案）
```

---

## 如何从复盘进入 Memory

1. 在「收尾」→「版本复盘」中完成复盘生成
2. 复盘结果会提取 `memory_items`（建议写入记忆的条目）
3. 每条建议旁有「追加到产品记忆」按钮，点击后：
   - 以 `release_review` 为 `source_type` 创建 Memory 条目
   - 按钮变为「已追加」（幂等，防止重复）
4. 同时，「标记任务完成」按钮会把当前选中任务状态更新为 `done`
5. 「生成交付包」按钮会汇总所有已生成内容并跳转到交付包视图

建议沉淀的内容类型：
- 架构决策（`architecture_rule`）
- 风险识别（`risk`）
- 产品决策（`decision`）
- 发布说明（`release_note`）

---

## API 端点速查

| 端点 | 方法 | 说明 |
|------|------|------|
| `/history/{id}/status` | PATCH | 更新任务状态（todo/in_progress/blocked/done）|
| `/fix-prompt` | POST | 根据 must_fix 生成修复提示词 |
| `/delivery-package` | POST | 按 `project_id` / `history_record_id` 从持久化线程生成交付包 Markdown |

---

## 单任务闭环检查清单

- [ ] 任务已从 `todo` → `in_progress`
- [ ] 编码提示词已生成
- [ ] 代码审查已运行
- [ ] must_fix 已全部处理（审查通过）
- [ ] 测试验收清单已生成
- [ ] 复盘已完成
- [ ] 至少一条 Memory 已沉淀
- [ ] 任务已标记为 `done`
- [ ] 交付包已生成（可选：复制给 Issue / PR）
