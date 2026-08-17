# M5 验证证据目录

本目录存放 M5 阶段（真实闭环验证）的每次操作证据。

---

## 目录结构规则

每次验证在本目录下新建一个子目录，命名规则：

```
YYYY-MM-DD-scenario-X
```

例如：

```
docs/evidence/m5/
  2026-06-28-scenario-a/
    final-result.md
    screenshots/
      step-01.png
      step-05-prd-output.png
    db-check.txt
  2026-06-28-scenario-c/
    final-result.md
    screenshots/
      settings-page-masked-key.png
      restart-history-persisted.png
    logs/
      backend-stderr-tail.txt
```

同一天同一场景跑多次，在目录名后加 `-v2`、`-v3`：

```
2026-06-28-scenario-a-v2/
```

---

## 每次验证必须有的文件

| 文件 | 说明 |
|------|------|
| `final-result.md` | 必须。基于 `docs/m5-evidence-template.md` 填写，包含通过/失败结论 |
| `db-check.txt` | 强烈建议。验证前后 SQLite 记录数对比 |

截图和日志可选，但场景 C（桌面成品）强烈建议提供设置页截图和进程检查输出。

---

## 可以提交到 git 的文件

- `final-result.md`（确保不含完整 API Key）
- 截图（确保截图中没有完整 Key）
- `db-check.txt`（纯数字/记录数，无敏感信息）
- 日志末尾 50 行摘要（不含 Key）

## 不能提交到 git 的文件

| 文件类型 | 原因 |
|---------|------|
| `.env` 文件 | 包含真实 API Key |
| `*.sqlite3` 数据库 | 包含用户数据，体积大 |
| 完整后端日志 | 可能包含请求详情 |
| 包含完整 API Key 的任何截图或文本 | 安全一票否决项 |
| 包含个人隐私信息的截图 | |

如果不确定某个文件是否安全，先不提交。

---

## 如何写 final-result.md

1. 从 `docs/m5-evidence-template.md` 复制模板
2. 按实际情况填写每个字段
3. 未能验证的步骤写"**未验证**"，不要写"N/A"或"通过"
4. API Key 只能以 masked 形式出现（`sk-...abcd`）
5. 最终结论必须是：**通过** / **失败** / **部分通过**（加粗，便于扫描）

---

## 获取 DB 记录数的命令

开发态（SQLite 文件在项目目录）：

```powershell
backend\.venv\Scripts\python.exe scripts\check_db.py
```

或直接查询：

```powershell
backend\.venv\Scripts\python.exe -c "
import sqlite3
conn = sqlite3.connect('backend/data/product_parliament.sqlite3')
print('history_records:', conn.execute('SELECT COUNT(*) FROM history_records').fetchone()[0])
print('product_memory_items:', conn.execute('SELECT COUNT(*) FROM product_memory_items').fetchone()[0])
conn.close()
"
```

桌面版（`%APPDATA%` 下的数据库）：

```powershell
backend\.venv\Scripts\python.exe -c "
import sqlite3, os
db = os.path.join(os.environ['APPDATA'], 'product-parliament', 'data', 'product_parliament.sqlite3')
conn = sqlite3.connect(db)
print('history_records:', conn.execute('SELECT COUNT(*) FROM history_records').fetchone()[0])
print('product_memory_items:', conn.execute('SELECT COUNT(*) FROM product_memory_items').fetchone()[0])
conn.close()
"
```

---

## 获取 .env SHA-256（桌面版）

```powershell
(Get-FileHash "$env:APPDATA\product-parliament\.env" -Algorithm SHA256).Hash
```

---

## 验证一票否决项清单

在写 `final-result.md` 前，检查以下每一项：

- [ ] `final-result.md` 中不含完整 API Key
- [ ] 截图中 API Key 输入框已用 type=password 遮盖，或截图前清空
- [ ] 设置页截图只显示 masked key（`sk-...xxxx`）
- [ ] 未提交 `.env` 文件
- [ ] 未提交 `*.sqlite3` 数据库文件

任何一项未勾选，该证据包无效。
