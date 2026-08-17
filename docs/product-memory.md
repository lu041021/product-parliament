# Product Memory 使用指南

## 什么是 Product Memory

Product Memory 是一组结构化的长期约束条目。生成请求只选择当前可见的 `active` 条目，并按 pinned、输入相关性、更新时间排序；每次生成都会记录实际使用的 Memory ID。

Memory 不是笔记，而是**对 AI 有约束力的产品决策**。写进 Memory 的内容，下一次生成时 AI 必须遵守。

---

## 什么是好 Memory

- **一条 Memory 只说一件事**：「技术栈固定为 React + FastAPI + SQLite，不引入新依赖」比「技术栈和架构决策」更有用
- **有明确立场**：「不做用户注册功能，只做本地单用户」比「考虑用户管理」更好
- **来自已发生的决策**：从 PRD 非目标、架构选择、复盘结论等真实输出中沉淀，而不是凭空写入
- **可以被验证**：「所有 API 返回 JSON，不返回 HTML」可验证；「代码要写好」不可验证

---

## 什么 Memory 应该归档

以下情况应归档（`archived`）：
- 该决策已被推翻或覆盖
- 约束范围已不再适用（如某个功能已删除）
- 与其他 Memory 合并后，原条目不再独立使用

**归档后不参与生成**，但不删除，可随时查看历史。

---

## Stale（疑似过期）

以下情况应标记为 `stale`：
- 该 Memory 可能已不准确，但不确定是否要归档
- 需要用户确认后再决定保留还是归档

`stale` 状态的 Memory **不参与生成**（与 `archived` 相同）。

确认后可以：
- 重新编辑并保存（回到 `active`）
- 归档

---

## 作用范围（scope）

| scope | 含义 |
|-------|------|
| `global` | 全局 Memory，所有项目生成时都会注入 |
| `project` | 项目 Memory，仅在对应项目中注入 |

生成上下文使用 `select_memory_context()`：只读取可见的 active 条目，global 对所有项目可见，project 只对匹配项目可见。

---

## 冲突处理规则

沉淀新 Memory 时，系统会做**规则级冲突检测**：

| 规则 | 说明 |
|------|------|
| 同 category | 同类别已存在 active Memory |
| tags 重叠 | 新 Memory 的 tags 与已有 Memory 有交集 |
| 同 source_record_id | 同一历史记录已沉淀过 |
| 标题相似 | 标题包含关系（大小写不敏感） |

触发冲突时，系统会显示**冲突警告**，列出可能重复的条目，由用户选择：
- **仍然保存新 Memory**：两条并存，可后续合并
- **取消**：不保存，去先编辑或合并已有条目

系统**不会自动删除或修改**已有 Memory。

---

## Memory 如何影响生成

符合可见性、相关性和预算的 Memory 会被选择后插入每次生成提示词的最前面：

```
Product Memory（长期产品约束，优先级高于一次性输入）：
## [产品定位] 面向个人开发者
...

以下任务必须在不违背上方 Product Memory 的前提下完成。
如果输入与 Memory 有冲突，以 Memory 为准，并在输出中简要说明调整原因。
```

影响的生成步骤：
- 想法转 PRD
- PRD 转技术方案
- 技术方案转任务
- 任务转编码提示词
- 代码审查
- 测试清单
- 版本复盘

每条生成结果会保存 `used_memory_ids` 和未纳入条目的原因。Context Rail 会显示本次实际使用的条目、来源和因条目数/字符预算未纳入的条目；点击条目可以打开详情。pinned 条目不会被静默截断。

---

## 哪里可以沉淀 Memory

推荐从以下输出中沉淀：

| 输出 | 推荐沉淀内容 |
|------|------------|
| PRD 的非目标（out_of_scope） | 明确不做的功能边界 |
| 技术方案的架构选择 | 技术栈、库、架构规则 |
| 任务拆解的验收标准 | 可复用的质量基线 |
| 审查结果的必须修复 | 持续要遵守的代码规范 |
| 版本复盘结论 | 下一阶段的方向和决策 |

在历史记录中点击「追加到产品记忆」可以快速从任意历史记录创建 Memory 条目。

---

## 管理原则

- **优先可见、可控、可撤销**：所有操作都有对应的反向操作（归档可查看、stale 可恢复）
- **不自动删除**：系统只归档或标记 stale，从不自动删除
- **不是黑箱**：Memory Influence Panel 始终展示哪些记忆正在影响生成
- **不弹窗打断**：冲突警告内联显示，不阻断工作流，用户可选择忽略继续保存

---

## 项目级 Memory Context 规则

### Global vs Project Memory

| 属性 | Global Memory | Project Memory |
|------|--------------|----------------|
| `scope` | `global` | `project` |
| `project_id` | `null`（不绑定项目）| 具体项目 ID |
| 影响范围 | 所有项目的所有生成 | 仅当前项目的生成 |

### 选择项目时的 Context 规则

当用户选择项目 A 后：
- **注入 context 的 Memory** = active global Memory + active project Memory（project_id = A）
- **不注入** 其他项目的 project Memory

当用户未选择任何项目时：
- **注入 context 的 Memory** = 所有 active Memory（global + 所有项目，保持旧行为）

### 旧数据兼容

旧版保存的 Memory（无 `project_id` 字段）会被读取为 `scope=global`、`project_id=null`，在所有项目中可见，不会丢失。

### 建议用法

- 适合 global Memory：技术栈规范、代码风格要求、通用架构规则
- 适合 project Memory：某个产品的定位、特定项目的非目标列表、项目专属决策

保存 project scope 的 Memory 时需先在顶部选择一个项目，否则会自动降级为 global。
