# 场景 B 安全检查记录

## .env 安全

```
桌面 .env 路径: %APPDATA%\product-parliament\.env
验证方式: 日志扫描（sk-[A-Za-z0-9-_]{20,} 模式）
KEY_SAFE: backend-stderr.log — no sk-XXXX... pattern
KEY_SAFE: backend-stdout.log — no sk-XXXX... pattern
```

## API 响应安全

- GET /product-memory 响应：不含 API Key 字段
- POST /product-memory 请求：只含 Memory 内容，不含 Key
- POST /idea-to-spec 请求：只含 idea 文本和 product_memory 上下文

## 数据库安全

```
DB_SHA256_BASELINE: a4a6c5bf748017b553bba569b2bbe7fab704a14a6cd332d11756dca083527684
DB_SHA256_FINAL:    5322303faae6e529640a73e6b2279a472b7fd38e2755a6b3cfaf18ac495be5b5
DB_CHANGED: true（预期，新记录写入）
```

## 临时文件

场景 B 验证使用以下临时文件（验证完成后清理）：
- `scripts/_scenario_b_baseline.py`
- `scripts/_scenario_b_run.py`
- `scripts/_b_result1.json`
- `scripts/_b_result2.json`
- `scripts/_b_memory_ctx_before.txt`
- `scripts/_b_memory_ctx_after.txt`

## 进程安全

```
验证前: NO_RESIDUAL: true
bundle 停止后: NO_RESIDUAL_AFTER_STOP: true
重启验证停止后: NO_RESIDUAL_AFTER_RESTART: true
```

## 一票否决项检查

| 否决项 | 状态 |
|--------|------|
| API Key 出现在响应/日志 | **未触发** |
| DB 被覆盖/损坏 | **未触发** |
| Memory 跨重启消失 | **未触发** |
| 残留进程 | **未触发** |
