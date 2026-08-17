# Prompt Lifecycle

## 能力边界

Product Parliament 有两条相关但不同的决策路径：基础生成工作流负责把产品资产向下游传递；Council 和 Agent Parliament 是决策辅助能力，不替代基础工作流，也不自动证明结果质量。

## 基础生成工作流

主链路是：

`想法 -> PRD -> 技术方案 -> 任务 -> 编码提示词 -> 代码审查 -> 测试验收 -> 版本复盘 -> Product Memory -> 交付包`

每个生成阶段都使用统一的 `history_records` 保存请求、响应和上下文，并在 `structured_data` 中保存 `history_record_id`、`source_record_id(s)`、`parent_record_id`、`used_memory_ids` 和 Memory 未纳入原因。下一阶段默认继承上一阶段的记录，手动编辑仍可覆盖输入。

历史回填会尽量恢复结构化结果、请求上下文和来源关系。交付包优先按项目或线程从持久化历史构建，刷新页面后仍可生成；没有可用历史记录时才使用当前 session 的 fallback。

## Product Memory 长期约束

生成上下文只选择当前可见的 `active` Memory：global 对所有项目可见，project 只对当前项目可见。选择顺序综合 pinned、category/tag/标题/关键词相关性和更新时间，并受明确的条目数和字符预算约束。pinned 条目不会被静默截断。

生成结果记录实际使用的 `used_memory_ids`。Context Rail 显示使用条目、来源以及因可见性、相关性或预算未纳入的条目；归档、stale、其他项目的 Memory 不进入生成上下文。

## Council 基础流程

Council 是固定角色、单模型、顺序执行的基础版流程。它适合对产品、用户、架构和任务计划做结构化对齐，带有历史、Memory 和最小 trace；它不是完整多模型议会，也不是异步多 agent 编排系统。

执行模式：`fixed_roles_single_model_sequential`

## Agent Parliament 决策流程

Agent Parliament 是独立的有界决策流，保留 direct baseline 对照，并按复杂度选择 `fast`、`standard` 或 `risk` 路径。每次执行带有最大调用次数、总耗时和 token 预算；角色超时、Verifier 超时、请求预算耗尽、JSON 解析失败和模型校验失败分别记录，不伪装成成功。

Judge 已完成但后续验证失败时，结果会保留可用的 Judge 内容并标记 `needs_review`。角色结果没有新增信息时会收敛；成本用量无法测量时明确标记 `cost_measurement: blocked`，不猜测成本。

## Prompt Preview

生成当前 prompt 预览：

```powershell
npm run prompt:preview
```

输出文件：

```text
docs/prompt-preview.md
```

## 版本与变更说明

| Prompt | Scope | Version | Change |
| --- | --- | --- | --- |
| idea_to_spec | core | v1.0.0 | 基础 PRD 输出结构 |
| prd_to_tech_plan | core | v1.0.0 | 技术方案中间层 |
| spec_to_tasks | core | v1.0.1 | 兼容技术方案输入 |
| task_to_coding_prompt | core | v1.0.0 | 可直接交给编码工具 |
| review_code_change | core | v1.0.0 | 围绕验收标准审查 |
| test_checklist | core | v1.0.0 | 手动验收与回归检查 |
| release_review | core | v1.0.0 | 复盘与沉淀建议 |
| council_product_owner | extension | v0.1.0 | 固定角色议会流基础版 |
| council_user_advocate | extension | v0.1.0 | 固定角色议会流基础版 |
| council_architect | extension | v0.1.0 | 固定角色议会流基础版 |
| council_task_planner | extension | v0.1.0 | 固定角色议会流基础版 |
| council_judge | extension | v0.1.0 | 固定角色议会流基础版 |

Agent Parliament 的运行时预算、降级和验证状态属于独立能力，不应与 Council 的基础 prompt 版本混为一谈。

## 回归对比

自动回归：

- `backend/tests/test_prompts.py`
- `backend/tests/test_routes.py`

人工回归：

1. 生成 `docs/prompt-preview.md`
2. 对照上一次版本看 prompt diff
3. 确认核心输出字段没有意外变更
4. 确认 council 仍然是固定角色、顺序流，不误写成完整多模型议会

## 质量评分 / 手工验收记录

| 日期 | 范围 | 方式 | 结果 |
| --- | --- | --- | --- |
| 2026-06-27 | core prompts | 自动测试 + 本地链路回归 | 通过 |
| 2026-06-27 | council prompts | 自动测试 + 议会流历史/Memory 回归 | 通过 |

人工质量备注：

- council 当前可用，但仍属于基础版扩展能力
- Judge 裁决已能给出结论、分歧、采纳理由、风险和下一步
- Agent Parliament 已覆盖 direct baseline、预算/超时边界和 `needs_review` 降级测试
- 仍未通过独立 benchmark 证明多角色结果优于单模型；benchmark 还需要关注结构完整性、约束覆盖、风险遗漏和人工可执行性
- 本地 Git 只读读取已覆盖路径、只读命令、超时、输出上限和敏感值脱敏测试，但不代表对任意仓库内容的安全性或正确性做了全面证明
