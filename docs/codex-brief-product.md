# Codex Brief 产品说明

## 产品定位

Product Parliament 把模糊想法整理成可以直接交给 Codex 执行的需求说明。它的核心成功标准是：用户输入一句不完整的想法后，得到一份无需重新整理、最多修改一次即可交给 Codex 的提示词。

## 默认流程

1. 输入想法，以及可选的背景和约束。
2. 产品负责人、用户代表、技术负责人和质疑者独立分析并互相质疑。
3. Judge 汇总真正的分歧、方案取舍、非目标和验收标准。
4. 信息不足时返回 `needs_clarification`，每轮最多 3 个问题。
5. 用户补充信息，或明确要求基于假设继续；后续请求通过 `parent_record_id` 继续同一条需求线程。
6. 信息足够时返回 `ready_for_codex`、Codex Brief 和最终 Codex 提示词。

## Codex Brief 契约

Brief 固定包含以下 11 个部分：

1. 要解决的问题
2. 目标用户和使用场景
3. 目标结果
4. 核心需求
5. 明确不做的事情
6. 用户流程
7. 验收标准
8. 技术约束
9. 方案取舍
10. 风险和假设
11. 给 Codex 的最终提示词

API 在保留历史字段的基础上增加：`codex_brief`、`codex_prompt`、`clarifying_questions`、`decision_status`、`requirements`、`non_goals`、`user_scenarios`、`acceptance_criteria`、`constraints`、`tradeoffs` 和 `open_questions`。

## 历史与 Memory

每次结果保存原始想法、角色观点、关键分歧、用户补充信息、最终 Brief 和父记录 ID。历史记录可以恢复并继续追问。结果不会默认写入 Product Memory，只有用户明确点击保存后才生成长期约束草稿。

## 验证方式

首轮产品验证使用 10 个真实想法，覆盖简单功能、模糊想法、技术约束、多方案和明确非目标。通过标准是至少 8/10 个结果可以直接交给 Codex、最多修改一次；信息不足时不能伪装成完整方案；provider 失败时不能返回伪成功结果。

360 条 benchmark 保留为 provider 稳定性和多角色诊断工具，不作为产品发布门槛，也不用于宣称 Agent Parliament 普遍优于 direct。
