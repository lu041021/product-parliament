# M5 验证包：真实场景操作手册

> 本文件定义 M5 阶段的四个验证场景。每个场景包含目的、前置条件、操作步骤、
> 期望结果、证据要求和失败判定。验证人完成后在对应场景目录写 `final-result.md`。
>
> **未验证的场景必须写"未验证"，不得写"通过"。**

---

## 场景 A：从想法到可执行开发提示词

**目的**：验证核心价值主张——用户输入一个真实产品想法，系统能端到端产出可交给编码 AI 执行的提示词。

**前置条件**：
- 后端运行（开发态或桌面 EXE 均可）
- API Key 已配置且 `GET /settings/model-config` 返回 `apiKeyConfigured: true`
- 前端可访问

**操作步骤**：

1. 打开"想法工作台"，点击"新建想法"
2. 输入真实想法标题和描述（不能用 lorem ipsum，必须是真实可开发的产品想法）
3. 确认想法出现在列表中，状态为 `inbox`
4. 点击"带入 PRD"，进入"想法转 PRD"页面
5. 点击生成，等待 PRD 输出（流式或完整）
6. 确认历史记录中出现该条目（`type=product_decision`）
7. 进入"构建 → 技术方案"，手动或点击串联按钮带入 PRD 内容
8. 生成技术方案，确认历史记录中出现 `type=tech_plan`
9. 进入"构建 → 任务拆解"，带入技术方案，生成任务列表（期望 ≥ 3 个任务）
10. 进入"执行 → 编码提示词"，选择第一个任务，生成编码提示词
11. 复制编码提示词，检查是否可以直接粘贴给 Cursor / 其他编码工具

**期望结果**：

- 每步都有历史记录写入（可在"历史"页查到）
- 编码提示词包含：任务目标、项目背景（来自 product_memory）、相关文件、实现要求、验收标准
- 提示词无需大改即可直接使用

**证据要求**：

- `docs/evidence/m5/YYYY-MM-DD-scenario-a/final-result.md`
- 历史记录数量：验证前后对比（`check_db.py` 或 SQLite 查询）
- 截图：想法列表、PRD 输出、编码提示词输出
- 可选：命令行 `curl` 输出或 API 响应 JSON 摘要

**失败判定**：

- 任一步骤输出为空或报错
- 编码提示词不包含任务目标或验收标准
- 历史记录未写入数据库（UI 看似成功但 DB 无变化）
- 步骤间需要用户离开应用才能继续（例如需要手动改数据库）

**当前验证状态**：**未验证**

缺什么：需要真实 API Key 配置和人工操作记录。`verify:local` 已覆盖接口层，但未覆盖完整用户场景。

---

## 场景 B：从历史记录到 Product Memory 再到下一次生成

**目的**：验证记忆机制——完成一次生成后，Product Memory 能被下一次生成引用，输出有可见差异。

**前置条件**：
- 场景 A 已完成至少一次生成（历史记录中有 PRD 或技术方案）
- API Key 已配置

**操作步骤**：

1. 进入"历史"页，找到场景 A 中生成的一条记录
2. 点击"沉淀到 Memory"，确认操作成功
3. 进入"Memory"页，确认新条目出现，状态为 `active`
4. 记录当前 Memory 条目的 `id` 和内容摘要
5. **不引用 Memory**：新建一个类似想法，生成 PRD，记录输出（输出 1）
6. **引用 Memory**：再次生成同一个想法的 PRD，此时 memory context 包含刚沉淀的内容，记录输出（输出 2）
7. 对比两次输出，检查输出 2 是否有引用 memory 中的具体内容（如项目技术栈、约束条件）
8. 查询 `GET /product-memory`，确认条目在 DB 中存在（非纯前端状态）

**期望结果**：

- Memory 条目写入 SQLite（不只是前端 state）
- 引用 Memory 的生成输出中，能看到对 memory 内容的引用或响应（不是完全相同的输出）
- `GET /product-memory` 返回的 `context_markdown` 不为空

**证据要求**：

- `docs/evidence/m5/YYYY-MM-DD-scenario-b/final-result.md`
- 两次生成输出的对比摘要（不需要全文，关键差异即可）
- `GET /product-memory` 的响应截图或 JSON 摘要
- DB 查询记录（`type=product_memory` 的记录数）

**失败判定**：

- Memory 条目只存在于前端，关闭页面或刷新后消失
- 引用 Memory 的生成与不引用完全相同（记忆无效）
- `GET /product-memory` 返回空列表

**当前验证状态**：**未验证**

已知风险：Memory 以字符串拼接方式传入 LLM，不保证 LLM 真的利用它。该场景是检验"记忆是否有用"的关键验证，目前只有技术实现，没有效果证据。

---

## 场景 C：本地桌面成品真实使用

**目的**：验证桌面 EXE 是真实可用的本地应用，而不只是"能跑"。

**前置条件**：
- `dist-electron/Product Parliament 1.0.0.exe` 存在（SHA-256 已记录）
- `%APPDATA%\product-parliament\.env` 尚未配置（测试首次配置流程）
- 或：使用隔离临时目录（类似 `verify:packaged` 的做法）

**操作步骤**：

1. 双击 EXE 启动，确认无 SmartScreen 以外的错误
2. 等待后端健康检查通过（状态栏变绿或主界面出现）
3. 进入"设置"页，输入 API Key，选择模型，点击"测试连接"
4. 确认"测试连接"返回成功，显示 masked key（不是完整 key）
5. 点击"保存配置"，确认成功提示出现（"保存成功，重启应用后生效"）
6. 关闭 EXE，重新启动
7. 验证 `.env` 文件已更新（`Test-Path "$env:APPDATA\product-parliament\.env"` 返回 True）
8. 重启后完成一条最小工作流：新建想法 → 生成 PRD
9. 再次关闭 EXE
10. 验证：
    - 无残留 `backend_server.exe` 进程（`Get-Process backend_server` 返回空）
    - SQLite 记录仍在（重启 EXE 后"历史"页能看到步骤 8 的记录）
    - `.env` 中 Key 以 mask 形式出现（`apiKeyPreview` 不含完整 key，`GET /settings/model-config` 验证）

**期望结果**：

- EXE 启动到可用 < 30 秒
- 设置页功能完整
- 数据跨重启持久化
- 无残留进程
- API Key 不出现在 UI、响应或日志文件中

**证据要求**：

- `docs/evidence/m5/YYYY-MM-DD-scenario-c/final-result.md`
- EXE 路径、大小、SHA-256
- 进程检查命令输出（PowerShell `Get-Process` 截图或文本）
- SQLite 记录数前后对比
- `.env` 内容摘要（只记录 key 名称，不记录 key 值；或记录 masked key）
- 设置页截图（显示 masked key，不是完整 key）

**失败判定**：

- 桌面 EXE 无法启动
- 设置页保存后 `.env` 未更新
- 重启后数据消失
- 关闭后 `backend_server.exe` 仍在运行
- 截图或日志中出现完整 API Key

**当前验证状态**：**部分验证**

`verify:packaged` 已通过（SQLite 持久化、无残留进程、隔离 userData），但设置页的首次配置流程和 `.env` 更新未经过 `verify:packaged` 验证（该脚本不测试设置页）。完整的场景 C 需要人工操作。

---

## 场景 D（可选）：代码审查闭环

**目的**：验证代码审查功能是否产生有价值的、可执行的审查结论。

**前置条件**：
- 有一个真实的代码改动（可以是本项目任意一次 commit 的 diff）
- API Key 已配置

**操作步骤**：

1. 从 git 获取一个真实 diff（`git diff HEAD~1 HEAD -- frontend/src/App.tsx`）
2. 进入"执行 → 代码审查"
3. 填写任务描述（对应 diff 的原始任务目标）
4. 填写验收标准（至少 2 条）
5. 粘贴 diff 内容
6. 生成审查结果
7. 检查输出是否包含：审查结论（通过/不通过/小修）、must_fix 项、suggestions 项、下一步建议
8. 判断：这些 must_fix 是否指向真实问题（不是泛泛而谈）

**期望结果**：

- 输出包含结构化审查结论
- `must_fix` 和 `suggestions` 不为空（如果真的有问题）
- 审查结果写入历史记录（`type=review`）
- 审查结果能指导用户决定下一步

**证据要求**：

- `docs/evidence/m5/YYYY-MM-DD-scenario-d/final-result.md`
- 使用的 diff 摘要（前 50 行）
- 审查输出摘要（passed/must_fix 数量/关键结论）

**失败判定**：

- 审查结论只说"通过"而无具体分析
- must_fix 是无法执行的泛泛建议
- 输出与输入 diff 无明显关联

**当前验证状态**：**未验证**（功能接口已通过后端测试，效果未经人工场景验证）

---

## 附：验证优先顺序建议

1. **场景 C 先跑**（桌面使用是整个产品的交付形态，一票否决项最多）
2. **场景 A 第二**（核心价值链路，也是评分权重最高的维度）
3. **场景 B 第三**（Memory 效果是"产品可用"与"技术可用"的分水岭）
4. **场景 D 可选**（对当前评分影响有限，可在核心场景通过后补）
