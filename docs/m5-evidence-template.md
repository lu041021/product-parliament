# M5 验证证据模板

复制本文件到对应场景目录（如 `docs/evidence/m5/2026-06-28-scenario-a/final-result.md`），
按实际情况填写。未能验证的项写"未验证"，不要填写"通过"或"N/A"来掩盖空白。

**安全提醒**：本文件不得包含完整 API Key。Key 只能以 masked 形式出现（如 `sk-...abcd`）。

---

## 基本信息

| 字段 | 值 |
|------|----|
| 验证日期 | YYYY-MM-DD |
| 验证人 | |
| Git commit | `git rev-parse --short HEAD` 的输出 |
| Git 状态 | 有/无未提交改动（`git status --short` 的输出） |
| 场景编号 | A / B / C / D |

---

## 环境信息

| 字段 | 值 |
|------|----|
| 验证模式 | 开发态（前后端分离启动）/ 桌面 EXE |
| EXE 路径 | （仅桌面模式填写） |
| EXE 大小（bytes） | （仅桌面模式填写） |
| EXE SHA-256 | （仅桌面模式填写） |
| 前端地址 | http://localhost:5173 或其他 |
| 后端地址 | http://localhost:8000 或其他 |
| API Key 配置状态 | 已配置 / 未配置 |
| API Key 预览（masked） | sk-...xxxx（只填最后 4 位） |
| 模型名称 | |
| Base URL | |

---

## 验证前状态

| 字段 | 值 |
|------|----|
| SQLite 历史记录数（验证前） | 运行 `SELECT COUNT(*) FROM history_records;` |
| SQLite Memory 条目数（验证前） | 运行 `SELECT COUNT(*) FROM product_memory_items;` |
| .env SHA-256（验证前） | `(Get-FileHash "$env:APPDATA\product-parliament\.env").Hash` |

---

## 操作记录

按场景步骤逐条填写，每步记录实际输入和实际输出摘要（不需要全文）。

### 步骤 1

- 操作：
- 输入摘要：
- 输出摘要：
- 截图路径：`screenshots/step-01.png`（可选）
- 是否符合期望：是 / 否（若否，说明差异）

### 步骤 2

- 操作：
- 输入摘要：
- 输出摘要：
- 是否符合期望：

（按实际步骤数继续）

---

## 验证后状态

| 字段 | 值 |
|------|----|
| SQLite 历史记录数（验证后） | |
| SQLite Memory 条目数（验证后） | |
| .env SHA-256（验证后） | |
| 是否有残留进程 | 是 / 否（`Get-Process backend_server` 输出） |

---

## 关键断言

| 断言 | 结果 | 说明 |
|------|------|------|
| 每步都有历史记录写入 DB | 通过 / 失败 / 未验证 | |
| 输出不为空 | | |
| API Key 未出现在响应中 | | |
| 数据跨重启持久化（场景 C 专用） | | |
| 无残留进程（场景 C 专用） | | |
| Memory 被下一次生成引用（场景 B 专用） | | |
| 代码审查包含 must_fix（场景 D 专用） | | |

---

## 最终结论

**结论**：通过 / 失败 / 部分通过

**得分估算（参考 m5-checklist.md 维度）**：

| 维度 | 分值 | 得分 |
|------|------|------|
| 真实闭环完整度（30分） | 30 | |
| 用户体验顺畅度（20分） | 20 | |
| 数据持久化与恢复安全（15分） | 15 | |
| 设置/Key/模型配置（10分） | 10 | |
| 桌面成品稳定性（10分） | 10 | |
| 验证证据完整性（10分） | 10 | |
| 错误处理与可诊断性（5分） | 5 | |
| **合计** | **100** | |

**失败原因**（如有）：

**下一步建议**：

---

## 附件清单

```
docs/evidence/m5/YYYY-MM-DD-scenario-X/
  final-result.md          # 本文件
  screenshots/             # 截图目录（PNG/JPEG）
    step-01.png
    step-02.png
    ...
  logs/                    # 日志摘要（不要提交完整日志）
    backend-stderr-tail.txt  # 最后 50 行
  db-check.txt             # check_db.py 或 SQLite 查询输出
```

**不得提交到 git 的文件**：
- `.env` 文件本身
- 包含完整 API Key 的任何文件
- 完整 SQLite 数据库文件（`*.sqlite3`）
- 完整后端日志（可提交末尾 50 行摘要）
- 包含用户个人隐私数据的截图
