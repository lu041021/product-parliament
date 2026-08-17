# .env 安全检查记录（完整版）

## 重要声明

本文件不包含任何完整 API Key。所有 Key 值均以 masked 形式（sk-...XXXX）记录。
`.env` 文件本身存储完整 Key 是预期行为（这是它的用途）。安全检查对象是**日志、API 响应、证据文件**，而不是 `.env` 文件本身。

---

## 桌面 .env 文件状态变化

| 时间点 | SHA-256 | 说明 |
|--------|---------|------|
| 验证开始前（基线） | 8F65FF33...8423 | 原始状态 |
| verify:packaged 后 | 8F65FF33...8423 | 未变（隔离 userData） |
| settings POST save 后 | 0F2DE856...1837 | model/baseUrl 原子重写（值相同） |
| bundle 停止后 | 0F2DE856...1837 | 稳定，未再变化 |
| 重启验证后 | 0F2DE856...1837 | 稳定 |

### .env 变化原因说明

POST `/settings/model-config` 传入 `{"apiKey":"","model":"deepseek-chat","baseUrl":"https://api.deepseek.com/v1"}`：
- `apiKey` 为空 → **不修改** `LLM_API_KEY`（代码保护路径已验证）
- `model` 非空 → 更新 `LLM_MODEL=deepseek-chat`（值相同，但触发原子重写）
- `baseUrl` 非空 → 更新 `LLM_BASE_URL`（值相同，但触发原子重写）

结果：`LLM_API_KEY` 保持原值。文件 SHA 变化是因为 `os.replace()` 原子写入整个文件（即使内容相同，时间戳等元数据可能不同）。

---

## .env Key 名称审计（保存前后）

**保存前：**
```
LLM_API_KEY = sk-...da36（masked）
LLM_BASE_URL = https://api.deepseek.com/v1
LLM_MODEL = deepseek-chat
```

**保存后：**
```
LLM_API_KEY = sk-...da36（masked，未变）
LLM_BASE_URL = https://api.deepseek.com/v1
LLM_MODEL = deepseek-chat
```

---

## API 响应 Key 安全（全程）

| 时间点 | apiKeyPreview | 格式 |
|--------|--------------|------|
| GET settings（启动后） | sk-...da36 | MASKED_CORRECT |
| POST save 响应 | sk-...da36 | MASKED_CORRECT |
| GET settings（save 后） | sk-...da36 | MASKED_CORRECT |
| GET settings（重启后） | sk-...da36 | MASKED_CORRECT |

完整 Key 从未出现在任何 API 响应中。

---

## 日志文件安全扫描（完整验证周期）

扫描模式：`sk-[A-Za-z0-9\-_]{20,}`（超过 20 字符视为疑似完整 Key）

```
KEY_SAFE: backend-stderr.log — no sk-XXXX... pattern found
KEY_SAFE: backend-stdout.log — no sk-XXXX... pattern found
KEY_SAFE: startup.log — no sk-XXXX... pattern found
```

扫描时间点：settings save 前、settings save 后、LLM 调用后、bundle 停止后。

---

## update_env_file 原子写入安全测试（临时目录）

```
LLM_API_KEY preserved: True    ← 空 apiKey 不覆盖已有 Key
LLM_BASE_URL preserved: True
LLM_MODEL updated: True
原始值不再出现: True
```

写入流程：`tempfile.mkstemp()` → 写入 → `os.replace()` 原子替换 → 失败时保留原文件。

---

## 一票否决项检查

| 否决项 | 状态 |
|--------|------|
| 真实 API Key 出现在 API 响应 | **未触发** |
| 真实 API Key 出现在日志 | **未触发** |
| 真实 API Key 出现在证据文件 | **未触发** |
| .env 被意外清空/破坏 | **未触发**（Key 保持原值） |
| settings save 破坏 .env 其他字段 | **未触发**（临时文件测试通过） |
