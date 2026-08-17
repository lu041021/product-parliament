# Product Parliament — 运行手册

可执行步骤集合，用于本地启动、测试、发布和应急回滚。

---

## 1. 本地启动

### 前提
- Python 3.12+，Node.js 18+
- 已复制 `.env.example` 为 `.env` 并填写 `LLM_API_KEY`

### 后端

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

健康检查：`curl http://localhost:8000/health` → `{"status":"ok"}`

> ⚠️ **安全边界说明**：后端无身份鉴权，仅设计为本机工具使用。
>
> **主要保护（始终生效，不受启动方式影响）**：`settings.py` 在每个请求层检查客户端 IP。凡访问 `settings/model-config` 等读写 API Key 的端点，如果请求来自非 loopback 地址（非 `127.0.0.1` / `::1` / `localhost`），一律返回 403。这层保护无论通过 `backend_server.py` 还是直接用 `uvicorn app.main:app` 启动都生效。
>
> **附加保护（仅 `backend_server.py` 作为主程序直接运行时）**：若 `--host` 为非 loopback 地址，启动时直接拒绝并退出，除非设置 `PP_ALLOW_REMOTE=1`。
>
> **显式远程模式**：`PP_ALLOW_REMOTE=1` 会同时绕过启动守卫和请求层检查，settings 端点对局域网/公网开放且无鉴权：
>
> ```bash
> PP_ALLOW_REMOTE=1 python backend_server.py --host 0.0.0.0 --port 8000
> ```
>
> ⚠️ 远程模式下，任何能访问该端口的客户端均可读取、修改、测试发送 API Key，请仅在受信任网络中使用。

### 前端

```bash
cd frontend
npm ci
npm run dev
# 浏览器打开 http://localhost:5173
```

---

## 2. 配置 Provider

编辑项目根目录 `.env`：

```bash
# 默认 provider（必填）
LLM_API_KEY=sk-xxx
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat

# 额外 provider（可选，供 role=provider:model 语法使用）
LLM_PROVIDER_OPENAI_API_KEY=sk-yyy
LLM_PROVIDER_OPENAI_BASE_URL=https://api.openai.com/v1
```

配置后重启后端，`GET /api/v1/product-parliament/settings/model-config` 的 `availableProviders` 会列出已配置的 provider 名称。

---

## 3. 跑测试

### 后端（250 个测试，约 10s，无真实 LLM 调用）

```bash
cd backend
.venv/Scripts/python -m pytest tests/ -q          # Windows
# source .venv/bin/activate && python -m pytest tests/ -q  # macOS/Linux
```

### 前端

```bash
cd frontend
npm test          # vitest（单元测试）
npx tsc --noEmit  # 类型检查
```

### 完整验证（发布前必跑）

```bash
# 后端
cd backend && .venv/Scripts/python -m pytest tests/ -q

# 前端三步
cd frontend
npm test
npx tsc --noEmit
npm run build
```

### 最小验证链路（UI 开发前必跑，在项目根目录执行）

按顺序依次运行，所有步骤均须通过才算基线健康：

```powershell
# 1. 后端全量测试（需显式设置 PYTHONPATH，basetemp 指向工作区内避免系统权限问题）
$env:PYTHONPATH='backend'; pytest --basetemp='.pytest-ci' backend/tests -q

# 2. 前端单元测试
npm run verify:log-rotation          # Electron 日志轮转回归（纯 Node，不启动 GUI）
npm --prefix frontend test           # vitest 单元测试

# 3. 前端构建
npm --prefix frontend run build

# 4. 桌面端冒烟（需 backend/.venv 存在；自动启动后端 + 静态前端，约 10-30s 后自动退出）
npm run verify:desktop
```

| 步骤 | 意义 | 失败时先查 |
|------|------|------------|
| 后端 pytest | 路由、服务逻辑、安全检查全覆盖 | 错误栈；确认 `PYTHONPATH=backend` 已设置 |
| verify:log-rotation | Electron 日志轮转逻辑 | 脚本输出 |
| 前端 vitest | 组件和 hook 单元逻辑 | 控制台报错 |
| 前端 build | TypeScript 类型 + 构建产物完整性 | `frontend/dist/index.html` 是否存在 |
| verify:desktop | 桌面壳端到端冒烟（PASS/FAIL 自动报告） | 见本手册 §6 排查；或查 `%APPDATA%\product-parliament\logs\` |

---

## 4. 发布前检查清单

```
[ ] git status 确认无未提交改动
[ ] 后端 pytest 全绿（0 failed）
[ ] 前端 vitest 全绿（0 failed）
[ ] 前端 tsc --noEmit 无错误
[ ] 前端 npm run build 成功
[ ] curl http://localhost:8000/health 返回 {"status":"ok"}
[ ] GET /api/v1/product-parliament/settings/model-config 返回正确 provider 信息
[ ] 手动跑一次 Agent Parliament 确认主流程正常
```

---

## 5. 回滚

### 回滚到上一个 commit

```bash
git log --oneline -5          # 找到目标 commit hash
git reset --hard <hash>        # 回退到该 commit（本地代码还原）
```

### 回滚到最近 checkpoint

本项目的 checkpoint commit 消息格式为 `checkpoint: ...`，可以快速定位：

```bash
git log --oneline | grep checkpoint  # 找到最近的 checkpoint
git reset --hard <checkpoint-hash>
```

回滚后重启后端服务即生效（本地工具，无需部署步骤）。

---

## 6. 常见问题排查

### 后端报 502，error_code 字段说明

| error_code | 含义 | 处理 |
|---|---|---|
| `upstream_error` | LLM API 网络/HTTP 错误 | 检查 API Key 余额、网络连通性 |
| `environment_blocked` | 本机系统/防火墙阻止了出站连接（见下方 Windows 出站受限章节） | 按错误信息里的排查步骤操作 |
| `provider_config_error` | Provider 配置缺失 | 检查 .env 里 LLM_PROVIDER_* 变量 |
| `parse_error` | LLM 返回非合法 JSON | 重试；若持续出现说明 prompt 有问题 |
| `service_error` | 服务内部错误 | 查看后端日志 |
| `internal_error` | 未预期异常 | 查看后端日志 |

### Windows 上 Electron 启动的后端出站连接被系统阻止

已确认的现象：在 Windows 上通过 Electron 打包/启动的后端进程，其出站 HTTP 请求可能被系统级出站策略（Windows 防火墙、企业安全软件、终端管控软件）拦截，报错为 `WinError 10013` / `WSAEACCES`（"以一种访问权限不允许的方式做了一个访问套接字的尝试"）。这不是代码 bug，也不是 LLM Provider 侧问题——是本机网络层直接拒绝了这次连接尝试。

后端已能识别这类错误，会在响应里返回 `error_code: environment_blocked`，并给出中文排查提示。排查顺序：

1. 在系统防火墙 / 安全软件的出站规则中，允许本应用（或 Electron/node 进程）联网
2. 以管理员身份重新启动应用后重试
3. 若问题持续，在终端直接启动后端服务（`backend/.venv/Scripts/python -m uvicorn app.main:app`）对比验证是否仍然失败——如果终端启动正常但 Electron 启动失败，说明策略是针对 Electron 进程路径的，需要在防火墙规则里单独放行该可执行文件路径

### pytest 找不到模块

确保用项目自己的 venv，不要用系统 python：

```bash
backend/.venv/Scripts/python -m pytest tests/ -q   # Windows
```

### 前端启动空白

检查后端是否在运行（端口 8000），以及 `.env` 里 `FRONTEND_ORIGINS` 是否包含前端地址。

### 数据库损坏恢复

现象：启动时报 SQLite 相关异常（如 `database disk image is malformed`），或历史记录列表接口返回 500。

```bash
# 1. 停止后端进程

# 2. 备份损坏文件（不要直接删除，保留现场）
cp backend/data/product_parliament.sqlite3 backend/data/product_parliament.sqlite3.bak-$(date +%Y%m%d)

# 3. 尝试用 sqlite3 自带工具修复（能恢复大部分场景）
sqlite3 backend/data/product_parliament.sqlite3.bak-* ".recover" | sqlite3 backend/data/product_parliament.sqlite3

# 4. 若修复失败，只能重建空库（历史记录会丢失，PRD/任务等数据不受影响，它们是重新生成的产物）
rm backend/data/product_parliament.sqlite3
# 重启后端会自动建表

# 5. 重启后端，确认 /health 恢复 {"status":"ok"}
```

预防：定期备份 `backend/data/product_parliament.sqlite3`（本地工具，无自动备份机制）。

### API Key 轮换

1. 在 provider 后台（如 DeepSeek/OpenAI 控制台）生成新的 API Key。
2. 编辑项目根目录 `.env`，替换对应变量：
   - 默认 provider：`LLM_API_KEY`
   - 额外 provider：`LLM_PROVIDER_<NAME>_API_KEY`
3. 重启后端进程使新 Key 生效（进程启动时一次性读取 `.env`，运行中修改不会自动重载）。
4. 验证：`curl http://localhost:8000/health` 应为 `{"status":"ok"}`；若仍为 `degraded` 且 `checks.api_key` 为 `false`，检查新 Key 是否粘贴完整、`.env` 格式是否正确（无多余空格/引号）。
5. 在 provider 后台吊销旧 Key。
6. 也可通过 `POST /api/v1/product-parliament/settings/model-config` 在运行中直接写入新 Key（无需重启），或直接编辑 `.env` 后重启，两种方式效果一致。
