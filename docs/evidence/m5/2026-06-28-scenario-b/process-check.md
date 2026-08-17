# 场景 B 进程检查记录

## 验证前

```
NO_RESIDUAL_BEFORE: true
```

## Bundle 运行期间

```
BUNDLE_PID: 40532（port 8030）
正常运行，无额外进程泄漏
```

## Bundle 停止后（第一次）

```
Stop-Process -Id 40532 -Force
NO_RESIDUAL_AFTER_STOP: true
```

## 重启验证（port 8031）

```
BUNDLE_PID: (new process)
RESTART_HEALTH: ok
HISTORY=26，MEMORY=2，持久化通过
```

## 重启停止后

```
NO_RESIDUAL_AFTER_RESTART: true
```

## 一票否决项

| 否决项 | 状态 |
|--------|------|
| 残留 backend_server.exe | **未触发**（全程无残留） |
