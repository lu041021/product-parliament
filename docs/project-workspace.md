# 项目级工作台（Project Workspace）

## 什么是 Project

Project 是 Product Parliament 的**上下文容器**，用于将想法、历史记录、任务、Memory 聚合在一起，形成一个独立的产品工作空间。

一个 Project 对应你正在推进的一条产品线或功能模块。

### Project 的边界（明确不做的事）

Project 是隔离上下文用的，不是项目管理系统。以下功能**当前明确不做，未来也不计划做**：

- 看板 / 燃尽图 / 排期
- 团队协作 / 多用户 / 权限系统
- 统计报表 / 进度百分比
- 跨成员流程编排

Product Parliament 的目标是**个人本地工作流**，Project 只负责隔离不同产品线或功能模块的上下文，不承诺任何项目管理能力。

---

## Project 如何聚合历史

创建项目后，以下操作都可以归属该项目：

| 操作 | 归属方式 |
|------|---------|
| 记录想法 | 自动带当前 project_id |
| 生成 PRD | 自动带当前 project_id |
| 生成技术方案 | 自动带当前 project_id |
| 任务拆解 | 自动带当前 project_id |
| 编码提示词 | 自动带当前 project_id |
| 代码审查 | 自动带当前 project_id |
| 测试清单 | 自动带当前 project_id |
| 版本复盘 | 自动带当前 project_id |
| Memory 沉淀 | 如 scope=project，绑定当前 project_id |

切换到项目 A 后，历史列表、想法列表、任务列表只显示属于项目 A 的记录。

---

## 旧记录 project_id 为空如何显示

旧数据的 `project_id` 为 `null`，代表"全局记录"：
- **未选择项目时**：可以看到所有全局记录
- **选择某个项目后**：全局记录（`project_id=null`）**不会显示**，只显示该项目的记录
- **想继续使用旧记录**：可以不选择项目，在全局视图下工作

这个设计保证旧数据不丢失，同时项目视图保持干净。

---

## Project Memory 和 Global Memory 的区别

参见 [product-memory.md](./product-memory.md#项目级-memory-context-规则)。

简单规则：
- 如果某条约束对所有产品都适用 → `scope=global`
- 如果某条约束只针对当前产品 → `scope=project`，并确保已选择项目

---

## 交付包和 Project 的关系

交付包（Delivery Package）优先按 `history_record_id` 恢复同一线程；也可以按 `project_id` 选择该项目各阶段最新记录。没有持久化记录时才使用当前会话的 fallback 内容。

## 本地仓库只读集成

Project 可以配置本地 Git 仓库路径。后端只允许读取当前分支、`git status`、`git diff` 和指定文件内容，固定使用 `shell=False`、参数白名单、5 秒超时、输出上限和敏感值脱敏。不会执行写入、提交、推送、删除或任意 shell 命令。

代码审查结果会保存 diff 来源和读取时间；未配置仓库或读取失败时，手动粘贴 diff 仍然可用。

但推荐流程是：
1. 选择当前项目
2. 在项目上下文下完成 PRD → 任务 → 审查 → 复盘
3. 最后生成交付包，此时交付包中的所有历史记录都属于同一个项目

---

## 项目状态

| 状态 | 含义 |
|------|------|
| `active` | 正在推进的项目 |
| `paused` | 暂停中，保留历史 |
| `archived` | 已归档，不再更新 |

状态不影响历史记录的可访问性，只用于界面过滤（如只看 active 项目）。

---

## 数据库迁移说明

`project_id` 列通过 `ALTER TABLE history_records ADD COLUMN project_id TEXT` 安全加入。

迁移规则：
- 旧库启动后自动执行，幂等
- 旧记录 `project_id = NULL`，不受影响
- 无需手动运行任何迁移命令

`ProductMemoryItem` 的 `project_id` 存储在 `structured_data.project_id` 字段中，通过 `_memory_item_from_record` 读取，向后兼容旧 Memory 条目。

Project 的 `repository_path` 存储在 `projects` 表中，旧数据库启动时会幂等添加该列。

---

## 相关文档

- [数据模型决策：统一 history_records 优先](./data-model-decision.md) — 说明为什么当前用统一表而非多表，以及未来拆表的触发条件
