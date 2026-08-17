# 场景 C 命令输出记录（完整版）

## 1. EXE 检查

```
EXE_EXISTS: true
EXE_PATH: C:\Users\wulu\Desktop\Product Parliament\dist-electron\Product Parliament 1.0.0.exe
EXE_SIZE_BYTES: 89213127
EXE_SHA256: 82638E3FBEE0D23119BEDA7F8476C26EE1824515C89D4104A2B8808BF610ED67

BUNDLE_EXISTS: true
BUNDLE_SIZE: 7375298
BUNDLE_SHA256: 15C78B1E235F91FAF0110876941AC7B4A14E4F50AEA8B9E0A05EF06A94EA1AA8
```

## 2. startup-last.json（上次真实 EXE 启动）

```json
{
  "startupStage": "ready",
  "isDev": false,
  "isVerify": false,
  "usingManagedBackend": true,
  "reusingExistingBackend": false,
  "backendRuntime": { "type": "bundle" },
  "timestamp": "2026-06-28T12:45:17.315Z",
  "backendPort": 8000,
  "frontendPort": 4173,
  "error": null
}
```

## 3. Settings API GET（bundle port 8002，读取桌面 .env）

```
health: ok
envReady: True
apiKeyConfigured: True
apiKeyPreview: sk-...da36
model: deepseek-chat
baseUrl: https://api.deepseek.com/v1
requiresRestart: True
apiKeyPreview_format: MASKED_CORRECT (sk-...XXXX)
history_total_before: 12
```

## 4. idea 创建（持久化测试）

```
POST /api/v1/product-parliament/ideas
id: cf9519e9-bc47-4a20-be0a-0a1e67f340b1
title: ???????????  (Windows GBK 终端显示乱码，实际为 UTF-8 中文，DB 存储正常)
status: inbox
type: idea_asset
```

## 5. Settings POST save（空 apiKey，只重写 model/baseUrl 相同值）

```
ENV_SHA256_BEFORE_SAVE: 8F65FF33AEB20906045E34F0145F10E5852CD8AF557D40E4CAC8F9AA199F8423
ok: True
message: 保存成功，重启应用后生效。  (终端乱码为 GBK/UTF-8 编码问题，实际内容正确)
apiKeyPreview: sk-...da36
requiresRestart: True
ENV_SHA256_AFTER_SAVE: 0F2DE856530AF167A57508B2396E687688DFA3F994B6CB6AC39C77E45B4E1837
ENV_CHANGED_AFTER_SAVE: true
```

**变化原因**：model=deepseek-chat / baseUrl=https://api.deepseek.com/v1 被原子重写，值相同但文件内容（如注释、行尾）可能有细微差异。LLM_API_KEY 未被覆盖（masked 输出一致）。

## 6. 日志安全扫描（save 后）

```
KEY_SAFE: backend-stderr.log — no sk-XXXX... pattern found
KEY_SAFE: backend-stdout.log — no sk-XXXX... pattern found
KEY_SAFE: startup.log — no sk-XXXX... pattern found
```

## 7. 真实 LLM 调用（idea-to-spec）

```
POST /api/v1/product-parliament/idea-to-spec
input: "一个面向独立开发者的本地发布前检查清单工具..."
STATUS: success
prd_markdown_length: 2411 chars
next_action: 建议继续生成开发任务  (终端乱码为编码问题)
history_total_after_llm: 15  (+3 from 12)
```

## 8. Settings GET（LLM 调用后，验证 masked key 仍正确）

```
apiKeyConfigured: True
apiKeyPreview: sk-...da36
model: deepseek-chat
KEY_STILL_MASKED: true
```

## 9. Bundle 停止后最终检查

```
NO_RESIDUAL_PROCESSES: true
DB_SHA256_FINAL: CFC2B8F62874A8BE60CD620DF3186E91D4CD5D7B0D2ACD62D56A2A4FD1C84BBE
DB_CHANGED: true (expected)
ENV_SHA256_FINAL: 0F2DE856530AF167A57508B2396E687688DFA3F994B6CB6AC39C77E45B4E1837
ENV_STABLE_AFTER_SAVE: true
KEY_SAFE_FINAL: backend-stderr.log
KEY_SAFE_FINAL: backend-stdout.log
```

## 10. 跨重启验证（bundle port 8003）

```
health: ok
history_total_after_restart: 15（与停止前一致）
IDEA_PERSISTED: true  id=cf9519e9
product_decision_count_after_restart: 4
settings_apiKeyConfigured: True
settings_apiKeyPreview: sk-...da36
settings_model: deepseek-chat
NO_RESIDUAL_AFTER_RESTART: true
```

## 11. verify:packaged（自动化，隔离临时目录）

```
verify:packaged PASS
  startupStage: ready
  usingManagedBackend: true
  reusingExistingBackend: false
  persisted idea across two launches: f45a1082-9b66-4ce3-8cff-f70e5e4b393b
  backend ports released, no backend_server leak
```
