# Product Parliament

## 当前产品入口：需求辩论

Product Parliament 的默认入口是“开始需求辩论”：用户输入一句不完整的想法，系统通过产品负责人、用户代表、技术负责人和质疑者多角色分析与互相质疑，最后整理成可以直接交给 Codex 的 `Codex Brief`。

核心流程是：输入想法 -> 多角色分析 -> 角色质疑 -> Judge 综合 -> 补充信息或确认假设 -> 生成 Codex Brief -> 复制最终提示词。

信息不足时只返回 `needs_clarification` 和最多 3 个问题；信息足够时返回 `ready_for_codex`、结构化 Brief 和最终 Codex 提示词。每次辩论会自动保存原始想法、角色观点、分歧、补充信息和结果到历史记录，继续追问会沿用父记录。只有用户明确点击保存，结果才会进入 Product Memory。

PRD、技术方案、任务、QA、复盘、交付包、Git diff 和多模型分配等旧能力仍保留在“旧工作流”中，不是默认主流程，也不作为第一发布门槛。benchmark 继续作为工程诊断工具，不用于宣称普遍优于 direct，也不阻塞核心产品验证。

面向个人开发者的 AI 产品工作台。

它不是“展示一堆生成能力”的 Demo，而是把你的日常节奏收口成一条可持续推进的链路：

想法 -> PRD -> 技术方案 -> 任务 -> 编码提示词 -> 审查 -> 验收 -> 复盘 -> Product Memory

当前前端已经整理成桌面型工作台：

- 左侧导航栏
- 顶部状态栏
- 中间主工作区
- 右侧上下文栏

现在还提供 Electron 桌面壳，可以把现有 Web 工作台直接作为本地桌面应用启动。

## 现在能做什么

### 核心能力

- 记录和管理想法资产
- 把想法带入 `想法转 PRD`
- 从 PRD 生成技术方案
- 从技术方案继续拆任务
- 从任务生成编码提示词
- 对代码改动做审查
- 生成测试验收清单
- 生成版本复盘
- 保存历史、回填历史、推进任务状态
- 沉淀 Product Memory，并支持追加、归档、删除、合并和追溯来源
- 生成阶段自动保存来源关系，刷新后可从持久化历史继续推进下一阶段
- 生成时按项目可见性、相关性和预算选择 Product Memory，并记录实际使用的 ID
- 配置本地 Git 仓库后可只读读取分支、状态、diff 和指定文件；手动粘贴 diff 仍可用

### 扩展能力

- Electron 桌面壳
- 固定角色议会流（基础版）
- Agent Parliament 有界决策流（含 direct baseline、调用/时间/token 预算和失败降级）

注意：

- 当前 council 只是第 4 阶段文档的基础对齐版。
- 它是 `固定角色、单模型、顺序执行` 的基础流。
- 它不是完整多模型议会，也不是多 agent 编排系统。
- Agent Parliament 的多角色结果不是质量保证；应结合 direct baseline、风险和 `needs_review` 状态人工判断。
- 缺少可计量用量时，结果会标记 `cost_measurement: blocked`，不会猜测成本。

## 推荐使用路径

1. 在 `想法工作台` 记录新想法。
2. 把想法状态分成 `inbox / reviewing / ready / parked`。
3. 选中一个值得继续推进的想法，点击“带入 PRD”。
4. 在 `想法转 PRD` 生成第一版 PRD。
5. 在 `PRD 生成技术方案` 整理前端、后端、数据、状态和实现风险。
6. 在 `技术方案拆任务` 拆出可执行小任务。
7. 选一个任务进入 `任务生成编码提示词`。
8. 编码完成后依次做 `代码审查`、`测试验收清单`、`版本复盘`。
9. 把值得长期保留的内容沉淀到 `Product Memory`。

## Web 版启动

### 1. 安装后端依赖

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### 2. 启动后端

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --app-dir backend
```

默认地址：

```text
http://127.0.0.1:8000
```

健康检查：

```text
http://127.0.0.1:8000/health
```

### 3. 安装前端依赖

```powershell
npm install --prefix frontend
```

### 4. 启动前端

```powershell
npm --prefix frontend run dev
```

默认地址通常是：

```text
http://127.0.0.1:5173
```

## Electron 桌面版启动

### 1. 安装根目录依赖

```powershell
npm install
```

### 2. 直接启动桌面壳

```powershell
npm run electron:dev
```

桌面壳会自动做这些事：

- 自动选择可用前端端口
- 优先使用 `8000` 作为后端端口
- 如果 `8000` 被别的服务占用，会自动切到下一个可用端口
- 如果 `8000` 上已经是本项目自己的后端，并且前端端口可复用，会直接复用
- 后端健康检查通过后再打开主界面
- 关闭桌面应用时，同时清理它自己拉起的后端和前端进程
- 记住窗口大小、位置和最大化状态
- 保证单实例，重复打开时聚焦已有窗口

如果启动失败，桌面壳会直接显示失败页，并给出这些入口：

- `重试启动`
- `打开日志目录`
- `打开诊断文件`
- `复制诊断摘要`

### 3. 生产构建

构建桌面包前，先安装 PyInstaller 等构建依赖（仅打包需要，不进生产运行依赖）：

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-build.txt
```

单独构建 PyInstaller 后端 bundle（`electron:pack` / `electron:dist` 会自动调用，无需手动）：

```powershell
npm run backend:bundle
```

`backend:bundle` 使用 `python -m PyInstaller`，如果未安装会立即失败并提示上面的安装命令。

生成未封装目录（含 bundle）：

```powershell
npm run electron:pack
```

生成 Windows portable 包：

```powershell
npm run electron:dist
```

`electron:dist` 会自动依次执行 `backend:bundle` → 前端构建 → electron-builder 打包，并复用本地 Electron Builder 缓存。

### 4. LLM API Key 配置（打包版）

打包后的 EXE 不包含 API Key。推荐用初始化脚本一键准备桌面环境：

```powershell
npm run desktop:setup
```

该命令会：

- 创建 `%APPDATA%\product-parliament` 及其 `data` / `logs` / `backups` 子目录
- 把仓库根目录的 `.env` 复制到 `%APPDATA%\product-parliament\.env`（已存在时默认不覆盖，加 `-Force` 才覆盖）
- 把开发数据库安全迁移到桌面数据库（详见下方“桌面数据初始化与迁移”）
- 全程不打印任何 Key 内容

如果不想用脚本，也可以手动把 Key 放到 userData 目录：

```text
%APPDATA%\product-parliament\.env
```

文件格式与开发态相同（参考仓库根目录 `.env.example`）：

```env
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT_SECONDS=60
```

确认 Key 是否已配置（不会打印 Key 本身）：

```powershell
Test-Path "$env:APPDATA\product-parliament\.env"
```

返回 `True` 即表示配置文件就位。EXE 启动时会自动读取此文件。如果文件不存在，EXE 仍然可以启动，但调用 LLM 的功能会返回鉴权错误。

`.env.example` 已纳入版本控制，只包含占位符；真实 `.env` 始终被 `.gitignore` 忽略，不会进入仓库、安装包或日志。

### 桌面数据初始化与迁移

开发版和桌面版使用**不同的数据库文件**，这是有意为之：

- 开发库：`backend\data\product_parliament.sqlite3`（跟随仓库，调试用）
- 桌面库：`%APPDATA%\product-parliament\data\product_parliament.sqlite3`（正式使用的个人数据）
- 备份目录：`%APPDATA%\product-parliament\backups`

`npm run desktop:setup` 的迁移规则（可安全重复执行，数据安全优先）：

- **运行前必须关闭桌面应用和后端**：脚本检测到 `Product Parliament` / `backend_server` 进程，或桌面库被占用时会立即停止（退出码 2），不会自动杀进程。
- 桌面库不存在、且开发库健康 → 迁移（先写临时文件，重新校验通过后再原子替换）
- 桌面库存在、健康且为空、开发库有数据 → 先把桌面库备份到 `backups`（文件名含时间戳），再迁移
- 桌面库已经有业务数据 → 不覆盖、不合并，`migration performed=False`，需要时请手动处理
- **桌面库损坏、无法读取或缺少 `history_records` 表 → 绝不当作空库覆盖**：脚本会复制一份只读诊断备份（`backups\*-corrupt-*.bin`）并以非零退出码停止，原库哈希保持不变
- 开发库损坏/缺表 → 立即失败，绝不修改桌面库
- 数据库检查全程使用 SQLite 只读模式（`mode=ro`），包含 `PRAGMA integrity_check` 和 `history_records` 表存在性检查；任何检查异常都不会被当作"0 条记录"
- 迁移使用 SQLite `backup` API（而非裸文件复制），临时文件写完后重新校验完整性、schema 和记录数，校验失败保留原库且不留半迁移文件

退出码：

- `0`：初始化完成或无需迁移
- `1`：配置（`.env`）或数据库检查失败
- `2`：检测到桌面应用 / 后端正在运行，或桌面库被占用
- `3`：迁移 / 替换失败（源或目标数据库异常）

隔离测试（完全在 `%TEMP%` 运行，绝不触碰真实 `%APPDATA%`）：

```powershell
npm run verify:desktop-setup
```

覆盖目标不存在 / 健康为空 / 已有数据 / 随机损坏字节 / 缺 `history_records` / 源损坏 / `integrity_check` 失败 / 幂等重跑 / `.env` 占位符与有效值 / 临时文件清理等场景，任一断言失败即返回非零。

诊断备份查看：损坏库的诊断副本位于 `%APPDATA%\product-parliament\backups\product_parliament-corrupt-<时间戳>.bin`。

注意事项：

- 不建议手工删除桌面数据库；如需恢复备份，**先关闭桌面应用**再操作。
- `.env` 缺少真实 `LLM_API_KEY`（为空或仍是 `your-api-key-here` 占位符）时，脚本会报告 `config (.env) ready: False` 并以退出码 1 结束，但不会打印 Key 内容，也不会自动改写。

## 本地验收

完整验收链（按顺序）：

```powershell
npm run verify:local           # 前端测试 + 前端 build + 后端 pytest
npm run verify:desktop-setup   # setup-desktop 数据安全场景校验（隔离临时目录，不碰真实数据）
npm run verify:log-rotation    # 桌面日志轮转策略单元校验（隔离临时目录）
npm run backend:bundle         # 构建 PyInstaller bundle（需先装 requirements-build.txt）
npm run verify:backend-bundle  # 随机端口 + 临时库验证 bundle 的 health/openapi/history/memory
npm run verify:desktop         # 实际拉起 Electron（未封装），断言 startup-last.json=ready
npm run electron:dist          # 打包 portable EXE（缺产物即失败，绝不复用旧 EXE）
npm run verify:packaged        # 隔离 userData 启动两次 EXE，验证持久化、无残留、不污染真实数据
```

Web 版验收：

```powershell
npm run verify:local
```

这个命令会依次执行：

1. 前端测试
2. 前端构建
3. 后端测试

说明：

- `verify:local` 现在通过 `scripts/verify-local.ps1` 顺序执行。
- 只有前端测试、前端 build、后端 pytest 都真实执行并通过，命令才会返回成功。
- 任何一个环节失败，都会立刻返回非零退出码，不再出现脚本假绿。

后端 bundle 验收：

```powershell
npm run verify:backend-bundle
```

单独验证 `backend/dist/backend_server/backend_server.exe` 能正常启动并响应健康检查和业务 API。

桌面壳启动验收（未封装，开发态 Python）：

```powershell
npm run verify:desktop
```

这个命令会：

1. 先构建前端
2. 实际拉起 Electron（使用 `backend/.venv` Python）
3. 成功启动后自动退出
4. 启动失败时立即以非零退出码结束，并在终端输出诊断摘要；完整报告仍写入 `startup-last.json`

打包 EXE 验收：

```powershell
npm run verify:packaged
```

这个命令会：

1. 启动 `dist-electron/Product Parliament 1.0.0.exe`（含 PyInstaller bundle）
2. 使用**独立临时 userData 目录**和**独立空闲端口**，不读取也不修改真实的 `%APPDATA%\product-parliament`，因此不会污染你的正式数据
3. 通过每次唯一的 verify run id + 诊断时间戳校验，确保读到的是本次启动的 `startup-last.json`，而不是旧报告
4. 运行期间校验 health / openapi / history / product-memory / 前端首页
5. 启动两次（同一隔离 userData）：第一次用不调用 LLM 的想法接口创建一条测试想法，第二次确认它仍然存在，证明 SQLite 跨重启持久化
6. 断言 `startupStage=ready`、`usingManagedBackend=true`、`reusingExistingBackend=false`
7. 退出后确认端口已释放、没有残留 `backend_server.exe` 进程，并清理临时 userData

> verify:packaged 全程在临时目录里跑，运行前后你的真实桌面数据库记录数保持不变。

## 桌面版和 Web 版的关系

- Web 版适合开发和调试单独前后端。
- Electron 版适合把整套工作台作为本地应用直接打开。
- Electron 版不重写业务逻辑，仍然复用当前 React/Vite 前端和 FastAPI 后端。
- 生产态 Electron 不走 `file://` 直开页面，而是由桌面壳在本地启动一个静态页面服务，避免静态资源和跨域问题。

## 常见问题

### 1. `electron:dev` 打不开窗口

先检查：

- 根目录依赖是否安装完成
- `backend\.venv\Scripts\python.exe` 是否存在
- `frontend/dist` 是否能正常构建

可以先跑：

```powershell
npm run electron:build
npm run verify:local
```

### 2. 后端端口被占用

桌面壳默认优先尝试 `8000`。

- 如果 `8000` 是别的服务，会自动切换到新的可用端口。
- 如果 `8000` 已经是 Product Parliament 自己的后端，桌面壳会尽量复用。

### 3. 静态资源路径异常

前端构建使用相对 `base`，同时生产态 Electron 不直接走 `file://`，而是走本地静态服务。

如果这里异常，优先重跑：

```powershell
npm run electron:build
```

### 4. 桌面包启动后后端报错

打包版使用 PyInstaller bundle（`resources/backend_bundle/backend_server/backend_server.exe`），不依赖 Python venv。

如果后端报错，先看 `%APPDATA%\product-parliament\logs\backend-stderr.log`。

重新打包：

```powershell
npm run electron:dist
npm run verify:packaged
```

### 5. 桌面壳启动失败时怎么排查

优先看桌面错误页里这 4 个动作：

1. `重试启动`
2. `打开日志目录`
3. `打开诊断文件`
4. `复制诊断摘要`

其中：

- 日志目录默认位于 Electron 的 `userData/logs`
- 最近一次启动诊断文件默认是 `userData/logs/startup-last.json`

在 Windows 上，通常会落在类似下面的位置：

```text
%APPDATA%\product-parliament\logs
```

如果你不确定具体位置，直接在错误页点击 `打开日志目录` 最省事。

诊断文件至少会记录：

- 当前启动阶段
- Electron / Node / Chrome 版本
- 前端端口 / 后端端口
- 前端地址 / 后端地址
- 是否在复用已有后端
- 后端运行时类型（`python` 或 `bundle`）及路径
- 日志目录
- 错误 message / stack

如果需要继续排查，把错误页里的 `复制诊断摘要` 结果直接贴出来就行。

### 6. 日志文件说明

桌面壳会分别记录：

- `backend-stdout.log`
- `backend-stderr.log`
- `frontend-stdout.log`
- `frontend-stderr.log`

它们都在同一个日志目录里，方便判断是后端没起来、前端 dev server 没起来，还是静态资源加载失败。

日志会自动轮转，不会无限增长：

- 上面 4 个日志加上 `startup.log`，单个文件超过 5 MB 时，会被重命名为 `.1`（如 `backend-stderr.log.1`），同时删除上一份 `.1`，然后重新写新文件。
- `startup-last.json` 不参与轮转，始终保留最近一次启动诊断。
- 轮转在每次启动时检查，失败也不会阻止应用启动。

### 7. Windows SmartScreen 提示

当前安装包没有代码签名。首次运行 EXE 时，Windows SmartScreen 可能弹出“已保护你的电脑”提示。点击“更多信息” → “仍要运行”即可。这是未签名个人应用的正常现象，不影响功能。

## 当前明确不做的范围

- 多用户
- 权限系统
- 团队协作
- 云同步
- 自动提交代码
- 自动更新
- tray
- 多窗口
- 完整的远程发布分发体系
- 看板 / 燃尽图 / 排期 / 统计报表（Project 只是上下文容器，不是项目管理系统）

当前版本的目标只有一个：

把它收口成你自己每天真会继续使用的个人产品工作台。

## Prompt 生命周期

当前已经补到最小闭环：

- Prompt Preview：`npm run prompt:preview`
- 版本号 / 变更说明：见 `docs/prompt-lifecycle.md`
- 回归对比：见 `backend/tests/test_prompts.py` 和 `docs/prompt-preview.md`
- 质量评分 / 手工验收记录：见 `docs/prompt-lifecycle.md`

Prompt Preview 输出文件：

```text
docs/prompt-preview.md
```
