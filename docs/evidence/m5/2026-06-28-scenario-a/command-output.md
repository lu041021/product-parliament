# 场景 A 命令输出记录

## 1. 验证环境

```
验证模式: 接口等效验证（非完整 UI 验证）
Bundle 版本: backend/dist/backend_server/backend_server.exe
Bundle SHA-256: 15C78B1E235F91FAF0110876941AC7B4A14E4F50AEA8B9E0A05EF06A94EA1AA8
桌面库: %APPDATA%\product-parliament\data\product_parliament.sqlite3
桌面 .env: %APPDATA%\product-parliament\.env
API Key: sk-...da36（masked）
模型: deepseek-chat
```

## 2. 基线检查

```
DB_SHA256_BEFORE: CFC2B8F62874A8BE60CD620DF3186E91D4CD5D7B0D2ACD62D56A2A4FD1C84BBE
NO_RESIDUAL_BEFORE: true
BUNDLE_PID: 35776
HEALTH: ok（port 8020）
HISTORY_BEFORE: 15
```

## 3. idea-to-spec（场景 A PRD 生成）

```
POST /api/v1/product-parliament/idea-to-spec
Input: "一个面向独立开发者的本地发布前检查清单工具。用户输入项目类型、发布目标和风险偏好后，系统自动生成发布前任务、风险提醒、回滚清单和最终确认步骤。"
Product memory: ""（空，第一次生成）

STATUS: success
prd_markdown_length: 2459 chars
HISTORY_AFTER_PRD: 19（+2：idea + product_decision）
```

注：历史从 17→19 是因为前一次调用生成了 17 条，场景 A 的 PRD 生成又加了 2 条。

## 4. spec-to-tasks（任务拆解）

```
POST /api/v1/product-parliament/spec-to-tasks
Input: PRD（2459 chars）
Product memory: ""

STATUS: success
TASK_COUNT: 5
任务列表:
  Task 1: 后端：创建数据库表并实现 CRUD 接口（5 AC, 4 files）
  Task 2: 前端：搭建主页面，实现列表展示和输入提交（4 AC, 5 files）
  Task 3: 前端：添加编辑和删除功能（4 AC, 3 files）
  Task 4: 前端：完善 loading、empty、error 状态（4 AC, 4 files）
  Task 5: 端到端测试：验证所有场景（5 AC, 0 files）
HISTORY_AFTER_TASKS: 20（+1：task）
```

## 5. task-to-coding-prompt（编码提示词，任务 1）

```
POST /api/v1/product-parliament/task-to-coding-prompt
Input task: 后端：创建数据库表并实现 CRUD 接口
Product memory: "这是一个面向独立开发者的本地发布前检查清单工具。技术栈：Python/FastAPI 后端，React/TypeScript 前端，SQLite 存储。"
Related files: ["backend/src/models/item.js", "backend/src/routes/items.js", "backend/src/app.js", "backend/package.json"]

STATUS: success
CODING_PROMPT_LEN: 639 chars
CHECKLIST_COUNT: 12
HISTORY_AFTER_CODING_PROMPT: 21（+1：coding_prompt be2f464c）
```

## 6. Bundle 停止后

```
NO_RESIDUAL_AFTER_STOP: true
```

## 7. 跨重启验证（bundle port 8021）

```
RESTART_HEALTH: ok
HISTORY_AFTER_RESTART: 21（与停止前一致）
CODING_PROMPT_PERSISTED: true id=be2f464c
TYPE_BREAKDOWN_AFTER_RESTART:
  coding_prompt: 2, idea: 4, idea_asset: 3, product_decision: 6
  product_memory: 1, release_review: 1, review: 1, task: 2, test_checklist: 1
NO_RESIDUAL_AFTER_RESTART: true
```

## 8. 最终 DB SHA-256

```
DB_SHA256_BEFORE: CFC2B8F62874A8BE60CD620DF3186E91D4CD5D7B0D2ACD62D56A2A4FD1C84BBE
DB_SHA256_AFTER:  A4A6C5BF748017B553BBA569B2BBE7FAB704A14A6CD332D11756DCA083527684
DB_CHANGED: true（预期，新记录写入）
```

## 9. API Key 安全

```
KEY_SAFE: backend-stderr.log — no sk-XXXX... pattern
KEY_SAFE: backend-stdout.log — no sk-XXXX... pattern
Settings GET apiKeyPreview: sk-...da36（全程 masked）
```
