# 27 · Paging 3：刷新为什么不是加载下一页

← [26 DataStore：两个并发加一为什么能变成二](26-datastore.md) · [内容目录](../CONTENTS.md) · [28 WorkManager：持久任务为何不是定时器](28-work.md) →

> **本课目标**：区分 generation、loadKey、失效和 retry。在仓库根目录运行 `python3 tools/study.py show 27` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

列表翻页失败后点“重试”，与下拉“刷新”有什么本质差别？把一次数据快照叫作一代 generation。翻页在这一代里补内容，刷新通常要换一代和一个新的 PagingSource。

> **源码范围**：Paging 3.3.2。

## 先走调用链

```text
Pager.flow 被收集 → PageFetcher 处理刷新信号 → generateNewPagingSource → 选 initialKey → PageFetcherSnapshot
新一代：doInitialLoad → PagingSource.load(Refresh) → 插页并更新状态 → 消费访问位置提示
同一代：靠近边界触发 Append 或 Prepend；错误可 retry；失效通知推动生成下一代
```

```mermaid
sequenceDiagram
    participant A as 列表
    participant B as Pager
    participant C as 工厂
    participant D as 数据源
    A->>B: 启动收集
    B->>C: 创建一代新数据源
    D-->>A: 刷新结果
    A->>D: 接近边界触发追加
    D->>B: 失效
    B->>C: 新代使用新实例
```

## 对着源码推演

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/PageFetcher.kt:210-220`

```kotlin
// 导读：工厂应创建新对象。把同一 PagingSource 当单例返回，换代时会触发检查。
val pagingSource = pagingSourceFactory()
if (pagingSource is CompatLegacyPagingSource) {
    pagingSource.setPageSize(config.pageSize)
}
// Ensure pagingSourceFactory produces a new instance of PagingSource.
check(pagingSource !== previousPagingSource) {
    """
    An instance of PagingSource was re-used when Pager expected to create a new
    instance. Ensure that the pagingSourceFactory passed to Pager always returns a
    new instance of PagingSource.
    """.trimIndent()
```

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/PageFetcher.kt:98-106`

```kotlin
// 导读：有旧状态时问新 source 如何定位刷新；随后关闭旧 snapshot 并取消上一代工作。
val initialKey: Key? = when (previousPagingState) {
    null -> initialKey
    else -> pagingSource.getRefreshKey(previousPagingState).also {
        log(DEBUG) { "Refresh key $it returned from PagingSource $pagingSource" }
    }
}

previousGeneration?.snapshot?.close()
previousGeneration?.job?.cancel()
```

`getRefreshKey` 解决“刷新后从哪里附近恢复”，不是问下一页。假定服务端页码从 1 起，当前锚点在第 7 页，该页 prevKey=6、nextKey=8，可用相邻键推回 7。若是 opaque cursor 或页大小改变，不能盲目加减。没有锚点时允许按协议返回 null。

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/PageFetcherSnapshot.kt:283-295`

```kotlin
// 导读：标记 REFRESH 加载中，再调用数据源；拿到 Page 后在锁内更新该代状态。
private suspend fun doInitialLoad() {
    stateHolder.withLock { state -> state.setLoading(REFRESH) }

    val params = loadParams(REFRESH, initialKey)

    log(DEBUG) { "Start REFRESH with loadKey $initialKey on $pagingSource" }

    when (val result = pagingSource.load(params)) {
        is Page<Key, Value> -> {
            // Atomically update load states + pages while still holding the mutex, otherwise
            // remote state can race here and lead to confusing load states.
            val insertApplied = stateHolder.withLock { state ->
                val insertApplied = state.insert(0, REFRESH, result)
```

`LoadResult.Page` 带数据和前后键；相应方向没有更多数据时给 null。`LoadResult.Error` 留给 UI 决定重试，`Invalid` 则表示这份结果已经不适合当前快照，应使其失效。重试不会自动把普通翻页错误变成刷新；刷新也不是把当前 key 强制加一。

与 Room 合用时可以让 RemoteMediator 负责网络和写库，UI 读数据库 PagingSource。数据库变更引发失效和重新读库，不要又在同一列表拼一份网络数组。第 24 课的 diff 代数是列表提交机制，名字相近却不是这个 source generation。Java 使用对应异步适配时也要保留每代新建的约束。

### 为什么 retry 还要记住上次滑到了哪里？

**源码 · paging-common-android:3.3.2**　`pg!commonMain/androidx/paging/PageFetcherSnapshot.kt:118-137`

```kotlin
// 导读：RemoteMediator 与本地 source 各有重试入口。遍历不是重跑全部方向，而是只处理 Error；边界加载需要失败时保存的提示。
remoteMediatorConnection?.retryFailed(remotePagingState)
// change source (local) states
sourceLoadStates.forEach { loadType, loadState ->
    if (loadState !is Error) return@forEach

    // Reset error state before sending hint.
    if (loadType != REFRESH) {
        stateHolder.withLock { state -> state.setLoading(loadType) }
    }

    retryLoadError(
        loadType = loadType,
        viewportHint = when (loadType) {
            // ViewportHint is only used when retrying source PREPEND / APPEND.
            REFRESH -> null
            else -> stateHolder.withLock { state ->
                state.failedHintsByLoadType[loadType]
            }
        }
    )
```

设这一代编号 G7，首刷已成功，向前没有更多数据，向后请求 cursor C3 时网络错误。`retry` 的意思不是“把列表拉回第一页”，而是在仍有效的 G7 重试失败边界。代码为非 REFRESH 恢复 `failedHintsByLoadType`；提示描述视口需求，不等于最终传给服务器的 cursor。真正的 key 还由当前分页状态与数据源决定。

若初次 REFRESH 失败，尚没有同样的后续视口进度可恢复，重试给的是 null hint；成功后在 141–149 行开始消费提示。若同时发生 invalidate，先记录新旧 source 身份，避免把新一代首刷误判成 retry 实现跳页。先在没有失效的对照组验证，再打开 Room 的失效联动。

## 设计模式与取舍

PagingSource 工厂隔离每代状态；分页加载有按需迭代的特点，RemoteMediator 协调远端和本地。分代能丢弃过期工作，但必须设计合理定位与数据主键。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分页键、数据存取和列表展示分开。 |
| OCP | 替换页码或 cursor 策略时隔离键计算。 |
| LSP | 新数据源遵守有效性与方向终止约定。 |
| ISP | UI 只发 refresh/retry，不直接调用内部 load。 |
| DIP | 向 Pager 提供工厂而非固定 source 实例。 |
| LoD | 列表项不访问分页状态锁或底层页表。 |

## 易混点与验证

- **loadSize 与服务端页码**：初次 loadSize 可大于 pageSize，计算 nextKey 需与服务端实际消费的范围一致。
- **cachedIn 与持久化**：在 scope 内共享分页数据不等于进程死亡后离线可用。
- **验证**：给工厂返回的 source 编号，记录 load 类型、key、loadSize 与响应。分别触发一次 APPEND 错误、retry、refresh，观察何时编号变化。

[闭卷练习 27](../exercises/27-paging.md) · ← [26 DataStore：两个并发加一为什么能变成二](26-datastore.md) · [内容目录](../CONTENTS.md) · [28 WorkManager：持久任务为何不是定时器](28-work.md) →
