# 解析 20 · ViewModel 与 SavedStateHandle：旋转和杀进程差在哪

[题面](../exercises/20-view-model.md) · [源码与讲义](../lessons/20-view-model.md)

## 1. 手推

不会。命中类型兼容对象就返回，特定 Factory 可能收到 onRequery。Factory 实例并非身份的一部分。

## 2. 改变条件

不一定。新 key 形成另一个条目，旧 key 仍可保留到 store 清理或该 key 被替换。不要用无限增长的 key 模拟缓存淘汰。

## 3. 排障与设计

小型可恢复查询可进 handle，结果以仓库或数据库为准，凭据走专门的安全存储与会话策略，避免进 Bundle 和日志。分别测试重建、退出账号及恢复旧任务。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
