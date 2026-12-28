# 解析 19 · LifecycleRegistry 与 repeatOnLifecycle：何时重新收集

[题面](../exercises/19-lifecycle.md) · [源码与讲义](../lessons/19-lifecycle.md)

## 1. 手推

两轮。中间两次 PAUSE 后仍为 STARTED，不触发该门槛的取消。STOP 请求取消第一轮，最后 START 启动第二轮。

## 2. 改变条件

不会。各次调用分别持有 observer 和 Mutex，旧任务在 STOP 后仍等下一次 START。应在一次性初始化位置注册，Fragment 以每轮 View 为界。

## 3. 排障与设计

记录 owner、注册 ID、收集轮次与上游执行 ID。两个同时活跃注册指向重复；同一注册两轮且各触发上游则是重启。再确认共享策略停止超时与上游真正 owner。

## 4. 注册时重入

calculateTargetState 还受当前父回调和相邻观察者的已确认状态约束。此时可追到 CREATED；待 A 完成，后续同步才有机会把 B 推至 STARTED。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
