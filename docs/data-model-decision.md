# 数据模型决策：统一 history_records 优先

## 原始规划中的多表方案

《Product Parliament.txt》的原始设计建议按记录类型分表：

| 表名 | 用途 |
|------|------|
| `product_idea` | 想法资产 |
| `product_spec` | PRD / 规格文档 |
| `build_task` | 构建任务 |
| `code_review_record` | 代码审查记录 |
| `product_decision` | 产品决策 |
| `product_memory` | 长期记忆 |

## 当前实际方案

使用**统一 `history_records` 表**承载全部历史记录和 Memory，通过字段区分类型：

| 字段 | 用途 |
|------|------|
| `type` | 记录类型（idea / spec / task / review / qa / release / memory 等） |
| `status` | 记录状态（inbox / reviewing / ready / parked / done 等） |
| `structured_data` | JSON 字段，存储各类型的结构化数据 |
| `project_id` | 归属项目（可为 null，表示全局记录） |

Memory 条目是 `type=memory` 的特殊记录，`structured_data` 中含 `scope`、`category`、`project_id` 等扩展字段。

## 为什么当前不拆表

1. **MVP 速度**：统一表结构大幅减少了初期的 schema 设计、迁移脚本和查询复杂度。
2. **减少迁移风险**：用户已有 SQLite 数据（`history_records`），拆表意味着数据迁移，存在不可逆风险。
3. **历史回填便利**：任何类型的记录都可以写入同一张表，无需在写入侧做类型路由。
4. **Memory 沉淀统一**：Memory 条目天然从历史记录提取，统一表使 `from-history` 操作无需跨表 JOIN。

## 当前方案的收益

- schema 简单，一张表可覆盖所有流程阶段
- 历史列表查询、分页、过滤逻辑统一
- 跨类型关联（如 Memory 追溯来源 idea）直接用 `source_history_ids`，无需跨表

## 当前方案的代价

- 不同类型的强类型约束依赖应用层校验，数据库层无法强制
- 复杂统计（如按类型聚合）查询需要带 `WHERE type=` 过滤
- `structured_data` 是 JSON，不能用数据库索引直接加速内部字段查询

## 未来什么时候才考虑拆表

满足以下任一条件时，可以评估拆表：

1. 历史记录规模超过 10 万条，且 `WHERE type=` 查询出现明显延迟（>200ms）
2. 需要复杂的跨类型统计报表（如按月汇总各类型记录数）
3. 各类型记录出现明显不同的写入/查询频率，需要独立的生命周期管理
4. Memory、Task、Idea 开始需要独立的扩展字段索引，且 JSON 查询无法满足性能要求

## 当前禁止事项

- **不为"贴合原始文档"而拆表**：原始多表方案是设计建议，不是实现约束
- **不做无业务驱动的迁移**：没有上述触发条件，不启动拆表
- **不破坏已有 SQLite 数据**：任何 schema 变更必须保持向后兼容，旧记录不受影响
- **不改变现有 API 响应结构**：前端依赖的所有接口字段保持稳定
