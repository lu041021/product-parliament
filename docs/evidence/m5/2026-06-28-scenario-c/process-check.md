# 进程检查记录（完整版）

## 验证开始前

```powershell
Get-Process | Where-Object { $_.Name -match "Product Parliament|backend_server" }
NO_RESIDUAL_PROCESSES_BEFORE: true
```

## verify:packaged 完成后

```
verify:packaged PASS
  backend ports released, no backend_server leak

Get-Process | Where-Object { $_.Name -match "Product Parliament|backend_server" }
NO_RESIDUAL_PROCESSES: true
```

## bundle 启动（port 8002，人工验证阶段）

```
BUNDLE_PID: 13168
health: ok（port 8002）
```

## bundle 停止后

```powershell
Stop-Process -Id 13168 -Force
Start-Sleep -Seconds 3
Get-Process | Where-Object { $_.Name -match "Product Parliament|backend_server" }
NO_RESIDUAL_PROCESSES: true
```

## 重启验证（bundle port 8003）

```
BUNDLE_PID: (new process)
health: ok（port 8003）
history_total_after_restart: 15（数据持久化）
```

## 重启验证停止后

```powershell
Stop-Process -Id $proc2.Id -Force
Get-Process | Where-Object { $_.Name -match "backend_server" }
NO_RESIDUAL_AFTER_RESTART: true
```

## startup-last.json 进程管理信息

上次真实 EXE 启动（2026-06-28T12:45:17.315Z）：
- `usingManagedBackend: true`（桌面壳管理后端生命周期）
- `reusingExistingBackend: false`
- `startupStage: ready`

## 一票否决项检查

| 否决项 | 状态 |
|--------|------|
| 关闭后 backend_server.exe 残留 | **未触发**（全程 4 次进程检查均无残留） |
