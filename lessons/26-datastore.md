# 26 · DataStore：两个并发加一为什么能变成二

← [25 Room：一次写入怎样让查询 Flow 更新](25-room.md) · [内容目录](../CONTENTS.md) · [27 Paging 3：刷新为什么不是加载下一页](27-paging.md) →

> **本课目标**：拆开排队、读改写、持久化和调用方恢复。在仓库根目录运行 `python3 tools/study.py show 26` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

两个协程同时把计数加一，为什么有的写法最后是 1，有的是 2？关键不是有没有调用 updateData，而是**读取旧值和计算新值是否在同一个受保护的变换里**。

> **源码范围**：DataStore Core 1.1.1。

## 先走调用链

```text
调用协程：updateData → 检查嵌套 → Message.Update(transform, ack, ...) → writeActor.offer → ack.await
写入处理：handleUpdate → transformAndWrite → coordinator.lock → 读当前数据 → 调用 transform
数据变化：writeData → 更新版本与存储 → 更新缓存 → 完成 ack；异常则向调用者传播
```

```mermaid
sequenceDiagram
    participant A as 写者甲
    participant B as Actor
    participant C as 写者乙
    participant D as 存储
    A->>B: 提交变换并等待回执
    C->>B: 再提交一个变换
    B->>D: 从零计算一并提交
    B-->>A: 完成
    B->>D: 重新从一计算二并提交
    B-->>C: 完成
```

## 对着源码推演

**源码 · datastore-core-android:1.1.1**　`ds!commonMain/androidx/datastore/core/DataStoreImpl.kt:164-177`

```kotlin
// 导读：队列里装的是变换函数和回执，不只是一个已经算完的值。await 是挂起等待，不是忙轮询。
override suspend fun updateData(transform: suspend (t: T) -> T): T {
    val parentContextElement = coroutineContext[UpdatingDataContextElement.Companion.Key]
    parentContextElement?.checkNotUpdating(this)
    val childContextElement = UpdatingDataContextElement(
        parent = parentContextElement,
        instance = this
    )
    return withContext(childContextElement) {
        val ack = CompletableDeferred<T>()
        val currentDownStreamFlowState = inMemoryCache.currentState
        val updateMsg =
            Message.Update(transform, ack, currentDownStreamFlowState, coroutineContext)
        writeActor.offer(updateMsg)
        ack.await()
```

同一个实例的调用通过写入方协调。`checkNotUpdating` 用上下文检测不允许的同实例嵌套。不要在 transform 内再次等待这个 store 的 update；外层占着进度而内层排在后面，无法取得进展。

**源码 · datastore-core-android:1.1.1**　`ds!commonMain/androidx/datastore/core/DataStoreImpl.kt:337-347`

```kotlin
// 导读：锁内先读最新值，再回到调用上下文执行变换。校验旧值没有被原地破坏，相等则跳过写入。
): T = coordinator.lock {
    val curData = readDataOrHandleCorruption(hasWriteFileLock = true)
    val newData = withContext(callerContext) { transform(curData.value) }

    // Check that curData has not changed...
    curData.checkHashCode()

    if (curData.value != newData) {
        writeData(newData, updateCache = true)
    }
    newData
```

教学对照（不可变 Settings）：

```kotlin
// 错：两个调用者都可能先拿到 0，随后两次都写常量 1。
val stale = store.data.first().count
store.updateData { old -> old.copy(count = stale + 1) }
// 对：A 从 0 算出 1，B 会从提交后的 1 算出 2。
store.updateData { old -> old.copy(count = old.count + 1) }
```

把两段当成独立实验。`withContext(callerContext)` 也意味着“底层有 I/O scope”不保证用户变换都在后台。变换中做慢网络操作会拖住排队写入，外部副作用还不能随文件一起回滚。

**源码 · datastore-core-android:1.1.1**　`ds!commonMain/androidx/datastore/core/DataStoreImpl.kt:356-364`

```kotlin
// 导读：版本更新先于存储写入，缓存更新排在写数据调用之后。不要把版本本身当成业务提交凭证。
storageConnection.writeScope {
    // update version before write to file to avoid the case where if update version after
    // file write, the process can crash after file write but before version increment, so
    // the readers might skip reading forever because the version isn't changed
    newVersion = coordinator.incrementAndGetVersion()
    writeData(newData)
    if (updateCache) {
        inMemoryCache.tryUpdate(Data(newData, newData.hashCode(), newVersion))
    }
```

只用与同一文件和进程模型匹配的实例管理方式。多进程访问需显式匹配相应实现，不能靠两个普通单进程实例互相感知。Java 调用者可把 suspend/Flow 封在明确的适配层，不应在 UI 上阻塞取 first。

### 为什么写入请求已经入队，调用方仍然可能收到异常？

**源码 · datastore-core-android:1.1.1**　`ds!commonMain/androidx/datastore/core/DataStoreImpl.kt:238-246`

```kotlin
// 导读：消息由写入方取出后才看当前缓存状态。完成回执包住计算的 Result，offer 成功不是变换成功。
private suspend fun handleUpdate(update: Message.Update<T>) {
    update.ack.completeWith(
        runCatching {
            val result: T
            when (val currentState = inMemoryCache.currentState) {
                is Data -> {
                    // We are already initialized, we just need to perform the update
                    result = transformAndWrite(update.transform, update.callerContext)
                }
```

**源码 · datastore-core-android:1.1.1**　`ds!commonMain/androidx/datastore/core/DataStoreImpl.kt:248-260`

```kotlin
// 导读：这里的三等号比较状态对象身份。若排队期间已经见到另一轮初始化失败，不让这一批旧请求盲目重复初始化。
is ReadException, is UnInitialized -> {
    if (currentState === update.lastState) {
        // we need to try to read again
        readAndInitOrPropagateAndThrowFailure()

        // We've successfully read, now we need to perform the update
        result = transformAndWrite(update.transform, update.callerContext)
    } else {
        // Someone else beat us to read but also failed. We just need to
        // signal the writer that is waiting on ack.
        // This cast is safe because we can't be in the UnInitialized
        // state if the state has changed.
        throw (currentState as ReadException).readException
```

举例：冷启动时两次更新 A、B 都看见初始状态 U。A 先执行读取并失败，缓存变成读错误 E。B 轮到时 `E !== U`，本轮可以直接把已有读取失败传给 B，而不调用 B 的 transform。稍后新请求 C 是在 E 上提交，若处理时仍然是同一份 E，就能再次尝试读取。

再区分“读失败”和“变换失败”：若当前已经有有效 Data，transform 先抛异常，这条路径不会走到本次 writeData。回执异常不代表执行者丢了消息。用日志分别记录入队、进入 transform、写入与调用方恢复；不要把上游读取失败统计成业务计算失败。

## 设计模式与取舍

这里结合消息串行处理、不可变值和异步回执。与第 07 课的内存 CAS 不同，持久化写入成本和失败语义也是协议的一部分。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 存储负责原子变换，业务提供纯数据规则。 |
| OCP | 替换序列化器可适配数据格式，注意兼容旧文件。 |
| LSP | 替代实现不能仅排队就宣称写入成功。 |
| ISP | 读者只要 Flow，写者只需要受控更新操作。 |
| DIP | 注入设置仓库，避免每个页面重复建 store。 |
| LoD | UI 不拼存储文件路径或接触内部版本号。 |

## 易混点与验证

- **串行与不丢更新**：串行执行两个“设置为 1”仍然是 1；变换必须使用传入的当前值。
- **DataStore 与 Room**：小型整体设置与多表关联查询是两类需求，不能因两者有 Flow 就互换。
- **验证（设备或 JVM DataStore 测试）**：用屏障确保两个错误示例先读完 0 再写，重建临时文件做正确对照；另让变换抛错，核对下一次成功读取的状态。

[闭卷练习 26](../exercises/26-datastore.md) · ← [25 Room：一次写入怎样让查询 Flow 更新](25-room.md) · [内容目录](../CONTENTS.md) · [27 Paging 3：刷新为什么不是加载下一页](27-paging.md) →
