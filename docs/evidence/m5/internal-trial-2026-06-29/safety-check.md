# 内部试用安全检查

验证日期：2026-06-29

## API Key 安全

```
KEY_SAFE_backend-stderr.log: True
KEY_SAFE_backend-stdout.log: True
```

扫描模式：`sk-[A-Za-z0-9-_]{20,}`
结果：全部安全，无完整 Key 出现在日志中

## 数据库安全

```
DB_SHA256_BEFORE: 63917F2C2CC17E1967E96964203DEAA707FB2E3DCFEF92F0E3F2756462A6E57A
DB_SHA256_FINAL:  77E9F9B1C8CC885EDA2759E96056EC9699AA779942011F46A89B6C1BC7F2E02A
DB_CHANGED: true（预期，三条链路写入 +16 条历史记录）
DB_NOT_OVERWRITTEN: true（SHA 变化有合理解释）
```

## 进程安全

```
NO_RESIDUAL_BEFORE: true
NO_RESIDUAL_AFTER_STOP: true（bundle port 8050 停止后）
NO_RESIDUAL_AFTER_RESTART: true（bundle port 8051 停止后）
```

## 数据完整性

```
HISTORY_BEFORE: 31
HISTORY_AFTER_CHAINS: 47（+16）
HISTORY_AFTER_RESTART: 47（跨重启持久化 ✓）
MEMORY_BEFORE: 2
MEMORY_AFTER: 3（+1，链路 2 沉淀）
MEMORY_AFTER_RESTART: 3（跨重启持久化 ✓）
```

## 三条链路 API 安全

- 所有请求走 POST body，不走 URL query
- product_memory 字段传输上下文，不含 API Key
- 响应中不含 API Key 字段

## 一票否决项

| 否决项 | 状态 |
|--------|------|
| API Key 出现在响应/日志 | **未触发** |
| DB 被覆盖/损坏 | **未触发** |
| 数据跨重启消失 | **未触发** |
| 残留进程 | **未触发** |
