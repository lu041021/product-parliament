# 场景 A 进程检查记录

## 验证开始前

```
NO_RESIDUAL_BEFORE: true
```

## Bundle 启动（port 8020）

```
BUNDLE_PID: 35776
HEALTH: ok（port 8020）
```

## 完整链路执行期间

Bundle 持续运行，无额外进程泄漏。

## Bundle 停止后（第一次）

```powershell
Stop-Process -Id 35776 -Force
NO_RESIDUAL_AFTER_STOP: true
```

## 重启验证（port 8021）

```
RESTART_HEALTH: ok
history_after_restart: 21（数据持久化）
CODING_PROMPT_PERSISTED: true id=be2f464c
```

## 重启 Bundle 停止后

```powershell
Stop-Process -Id $proc2.Id -Force
NO_RESIDUAL_AFTER_RESTART: true
```

## 一票否决项检查

| 否决项 | 状态 |
|--------|------|
| 关闭后 backend_server.exe 残留 | **未触发**（全程无残留） |
