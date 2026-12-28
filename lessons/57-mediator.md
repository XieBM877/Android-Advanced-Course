# 57 · RemoteMediator：网络页与本地事实怎样一致

← [56 Room migration：升级成功如何证明没有丢数据](56-migration.md) · [内容目录](../CONTENTS.md) · [58 WorkManager 链：依赖失败、约束与重复执行](58-work-chain.md) →

> **本课目标**：给游标和数据设计可恢复的原子提交协议。在仓库根目录运行 `python3 tools/study.py show 57` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

下拉刷新后第二页偶尔缺一段数据，网络返回却正常。先看服务器游标和本地行是不是同一批提交：写了新游标但没写入行，下一次就会永远跨过那一页。

## 先走调用链

```text
RemoteMediator.initialize → 判断是否必须先刷新 → Accessor 管理边界请求
load(REFRESH 或 APPEND) → 读取对应分区游标 → 网络 → 在本地事务中核对代次并更新行和游标
提交后 → Room 失效 → PagingSource 新一代 → UI 读取本地事实
```

```mermaid
sequenceDiagram
    participant A as UI
    participant B as Paging
    participant C as Mediator
    participant D as 数据库
    participant E as 服务端
    A->>B: 需要下一页
    B->>C: APPEND 与当前状态
    C->>D: 读取分区游标 C1
    C->>E: 请求 C1
    E-->>C: 行与下一游标 C2
    C->>D: 同一事务提交行和 C2
    D-->>A: 失效后重新查库
```

## 对着源码推演

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/RemoteMediatorAccessor.kt:444-452`

```kotlin
// 导读：LAUNCH_INITIAL_REFRESH 会先把两个边界置为 REQUIRES_REFRESH。它不是要求本地旧数据立即消失。
override suspend fun initialize(): RemoteMediator.InitializeAction {
    return remoteMediator.initialize().also { action ->
        if (action == RemoteMediator.InitializeAction.LAUNCH_INITIAL_REFRESH) {
            accessorState.use {
                it.setBlockState(LoadType.APPEND, REQUIRES_REFRESH)
                it.setBlockState(LoadType.PREPEND, REQUIRES_REFRESH)
            }
        }
    }
```

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/RemoteMediatorAccessor.kt:320-324`

```kotlin
// 导读：调用远端加载逻辑，结果是一次同步尝试的协议，并不是直接把网络数组交给 Adapter。
pendingPagingState?.let {
    val loadResult = remoteMediator.load(LoadType.REFRESH, pendingPagingState)
    launchAppendPrepend = when (loadResult) {
        is MediatorResult.Success -> {
            accessorState.use {
```

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/RemoteMediatorAccessor.kt:330-335`

```kotlin
// 导读：刷新报告已到末尾时，边界状态一并完成。错误地总返回 true 会让下拉后再也没有下一页。
it.clearPendingRequest(LoadType.REFRESH)

if (loadResult.endOfPaginationReached) {
    it.setBlockState(LoadType.REFRESH, COMPLETED)
    it.setBlockState(LoadType.PREPEND, COMPLETED)
    it.setBlockState(LoadType.APPEND, COMPLETED)
```

教学提交协议：令分区 `p=(account,query,sort)`，请求携带刷新代次 g、所用游标 C1。事务内确认当前代次仍是 g，且 APPEND 的前置游标仍是 C1；再按稳定业务 ID 合并行、写入 C2。若已经是 C2，可能另一次重放先成功，应重新判断，不重复推进。新旧请求都查同一个词时，只比较 query 不够。网络放在事务外，避免占着写连接等待远端。

刷新不要在发出 HTTP 之前就删掉离线数据。成功拿到合法新页再在同一事务替换该分区。游标是否终止按服务协议，不要假设空列表必定无下一页；对游标不前进设置保护与观测。Java 异步适配与 Kotlin suspend 均需定义取消和提交边界。

## 设计模式与取舍

Mediator 在网络和本地事实间协调；事务保护行与进度一致，代次检查保护跨时间顺序，两者不能互相替代。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 网络抓取、游标计算和展示解耦。 |
| OCP | 可替换页码或 cursor 服务。 |
| LSP | 同一加载重复执行不能跳页。 |
| ISP | 页面只观察 LoadState 与分页结果。 |
| DIP | 测试注入可重放的网络页和临时数据库。 |
| LoD | 不要从 Adapter 最后一格猜服务端游标。 |

## 易混点与验证

- **source 与 mediator**：本地查询成功与远端刷新失败可同时发生，已有列表可继续显示。
- **retry 与 refresh**：重试失败尝试，不代表无条件清空代次和历史。
- **验证**：分别在响应后、事务中、提交后注入失败；重启后对比 ID 集合与下一游标，再模拟两个账号复用相同 query。

[闭卷练习 57](../exercises/57-mediator.md) · ← [56 Room migration：升级成功如何证明没有丢数据](56-migration.md) · [内容目录](../CONTENTS.md) · [58 WorkManager 链：依赖失败、约束与重复执行](58-work-chain.md) →
