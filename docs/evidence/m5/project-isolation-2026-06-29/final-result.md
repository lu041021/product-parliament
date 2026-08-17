# 项目级工作台 · 桌面收口验证

日期：2026-06-29  
验证人：自动化脚本 + Kiro

---

## 1. EXE 信息

| 项目 | 值 |
|------|---|
| EXE 路径（构建产物）| `dist-electron/Product Parliament 1.0.0.exe` |
| 桌面 EXE 路径 | `C:\Users\wulu\Desktop\Product Parliament 1.0.0.exe` |
| SHA-256 | `3AE0169A40247B7CD2787A9176E662963BCDF78BF05BEBFE1ECFC2EFE9A12038` |
| 文件大小 | 89,234,735 bytes |
| 构建时间 | 2026-06-29T10:28:54.720Z |
| 源/桌面 SHA 一致 | ✅ True |

---

## 2. verify:local 结果

```
前端测试：37/37 ✅
后端测试：114/114 ✅
TypeScript：零错误 ✅
Build：成功 ✅
verify:local：全绿 ✅
```

---

## 3. electron:dist 结果

```
portable-dist PASS
  path:      dist-electron/Product Parliament 1.0.0.exe
  size:      89234735 bytes
  sha256:    3ae0169a40247b7cd2787a9176e662963bcdf78bf05bebfe1ecfc2efe9a12038
  buildTime: 2026-06-29T10:28:54.720Z
```

---

## 4. verify:packaged 结果

```
verify:packaged PASS
  runId:                  verify-5356-1782729003002
  startupStage:           ready
  usingManagedBackend:    true
  reusingExistingBackend: false
  persisted idea across two launches: f4a4182c-6516-446d-8c2a-2b616c38efbc
  backend ports released, no backend_server leak
```

---

## 5. 项目 A/B 历史隔离验证

使用 FastAPI 测试后端，创建项目 A（`b6231e64`）和项目 B（`29361799`）：

| 验证项 | 结果 |
|--------|------|
| ideaA (project_id=A) 归属项目 A | ✅ |
| ideaB (project_id=B) 归属项目 B | ✅ |
| 项目 A 历史查询只返回 ideaA | ✅（条数=1，包含ideaA=True，包含ideaB=False）|
| 项目 B 历史查询只返回 ideaB | ✅（条数=1，包含ideaA=False，包含ideaB=True）|
| history detail 返回 project_id | ✅（detail.project_id = projA.id）|

---

## 6. Memory Context 隔离验证

使用独立测试后端，精确 ID 比对：

| 验证项 | 结果 |
|--------|------|
| Global Memory 在项目 A items 中可见 | ✅ |
| Project A Memory 在项目 A items 中可见 | ✅ |
| Global Memory 在项目 B items 中可见 | ✅ |
| Project A Memory 在项目 B items 中不可见 | ✅（False）|
| 项目 A context 长度 > 项目 B context 长度 | ✅（724 > 658）|
| 标记 Project A Memory 为 stale 后，项目 A context 不再包含 | ✅ |
| summary.project_id 正确返回 | ✅ |
| detail.project_id 正确返回 | ✅ |

**总结：ISOLATION VALIDATION PASS**

---

## 7. 安全检查

| 检查项 | 结果 |
|--------|------|
| API Key 泄漏（日志/响应/URL） | 无（不启动真实 LLM，不涉及 Key）|
| 后端端口残留 | 无（verify:packaged 已确认 no backend_server leak）|
| 旧数据兼容（project_id=null 记录） | ✅（未选择项目时全局可见）|

---

## 8. 残留风险

| 风险 | 等级 | 说明 |
|------|------|------|
| 选择项目后旧全局记录（project_id=null）不在项目视图中显示 | 低 | 预期行为，文档已说明 |
| project Memory 的 project_id 存储在 structured_data 中 | 低 | 功能正确，未来可优化为独立列 |
| ContextRail MemoryInfluencePanel 未区分 global/project 数量 | 低 | 显示的是过滤后的数量，功能正确 |

---

## 9. 结论

项目级工作台可以标记为**完成**：

- ✅ project_id 从创建 → 生成 → 历史 → 过滤 形成完整闭环
- ✅ global Memory 对所有项目生效
- ✅ project Memory 只对当前项目生效
- ✅ stale/archived Memory 不进入 context
- ✅ 旧数据向后兼容
- ✅ 桌面 EXE 已更新并验证
- ✅ verify:packaged PASS
