# 07 · Flow 与 StateFlow：为什么 UI 跳过了中间值

← [06 Job：一个子任务失败，谁要陪它结束](06-job.md) · [内容目录](../CONTENTS.md) · [37 Channel 与 SharedFlow：发成功怎么还能丢](37-channel.md) →

> **本课目标**：区分冷流执行、相等合并、慢订阅者与事件。在仓库根目录运行 `python3 tools/study.py show 07` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

网络层写了 `Loading → Data → Data`，UI 可能只画一次 Data。先区分三件事：冷流是否重新执行、生产者是否接受新状态、订阅者何时真的读到它。

> **源码范围**：kotlinx.coroutines 1.10.2。

## 先走调用链

```text
冷流：flow { ... } → SafeFlow → 每次 collect → collectSafely → 执行 block
热状态：MutableStateFlow.value= → updateState → 唤醒订阅槽
每个 collector：读当前值 → 检查取消 → 与上次值比较 → emit 或等待
```

```mermaid
sequenceDiagram
    participant A as 生产者
    participant B as 状态槽
    participant C as 订阅者
    A->>B: 写入 B
    B->>C: 标记有更新
    A->>B: 订阅者恢复前再写 C
    C->>B: 真正运行时读取最新快照
    B-->>C: 只见 C 不一定见 B
```

## 对着源码推演

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/Builders.kt:55-58`

```kotlin
// 导读：此处保留 block 而非它的执行结果。两个独立 collect 会分别进入。
private class SafeFlow<T>(private val block: suspend FlowCollector<T>.() -> Unit) : AbstractFlow<T>() {
    override suspend fun collectSafely(collector: FlowCollector<T>) {
        collector.block()
    }
```

把 `api.load()` 写在 `flow { emit(api.load()) }` 里面，重新收集可能重新发请求。先算好值再放进 flow，重收集只重走发射代码。StateFlow 则有当前值，新订阅者读到的是订阅时可见的最新状态，不是从创建日起的完整历史。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/StateFlow.kt:329-334`

```kotlin
// 导读：expectedState 用于 CAS；相等时可以成功返回却完全不发新通知。
synchronized(this) {
    val oldState = _state.value
    if (expectedState != null && oldState != expectedState) return false // CAS support
    if (oldState == newState) return true // Don't do anything if value is not changing, but CAS -> true
    _state.value = newState
    curSequence = sequence
```

修改 `state.value.items` 内部同一列表，再把旧对象或共享该列表的浅 copy 放回去，旧快照已被一起改写。比较时两边一样，等于把“变更前的证据”擦掉。应产生独立不可变快照，如 `state.update { it.copy(items = it.items + row) }`。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/StateFlow.kt:396-406`

```kotlin
// 导读：唤醒不是携带一个历史值。慢消费者恢复时重新读当前值，再和自己已发出的上一个值比较。
val newState = _state.value
// always check for cancellation
collectorJob?.ensureActive()
// Conflate value emissions using equality
if (oldState == null || oldState != newState) {
    collector.emit(NULL.unbox(newState))
    oldState = newState
}
// Note: if awaitPending is cancelled, then it bails out of this loop and calls freeSlot
if (!slot.takePending()) { // try fast-path without suspending first
    slot.awaitPending() // only suspend for new values when needed
```

假设已经展示 A，在订阅协程重新获得执行权之前写 B 再写 A。两次写都可能通过写端比较，读端却只看到 A，因此不追加回调。与单次写入 A 被写端过滤是两种不同原因。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/StateFlow.kt:229-236`

```kotlin
// 导读：并发修改使 CAS 失败时会重新执行 function，不要把日志计费或网络请求放进去。
public inline fun <T> MutableStateFlow<T>.update(function: (T) -> T) {
    while (true) {
        val prevValue = value
        val nextValue = function(prevValue)
        if (compareAndSet(prevValue, nextValue)) {
            return
        }
    }
```

Java 的 `volatile` 读写也不能让两个 `read + 1 + write` 原子化。Kotlin 的 `update` 解决单个 StateFlow 的原子更新，不协调数据库和另一个状态对象。

### 写者在通知期间又来了一位，谁负责叫醒订阅者？

`_state` 保存最新数据，`sequence` 协调通知，订阅槽只提示需要再读。三个量不能合并成“每个值都有一个排队回调”。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/StateFlow.kt:335-342`

```kotlin
// 导读：读到偶数的写者把序列变成奇数，承担通知；遇到正在通知的奇数时只加 2 并返回，仍保持奇数。
if (curSequence and 1 == 0) { // even sequence means quiescent state flow (no ongoing update)
    curSequence++ // make it odd
    sequence = curSequence
} else {
    // update is already in process, notify it, and return
    sequence = curSequence + 2 // change sequence to notify, keep it odd
    return true // updated
}
```

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/StateFlow.kt:351-365`

```kotlin
// 导读：在锁外逐槽标记，回锁比较本轮看到的序列。变了就再走一轮，没变才恢复偶数。
while (true) {
    // Benign race on element read from array
    curSlots?.forEach {
        it?.makePending()
    }
    // check if the value was updated again while we were updating the old one
    synchronized(this) {
        if (sequence == curSequence) { // nothing changed, we are done
            sequence = curSequence + 1 // make sequence even again
            return true // done, updated
        }
        // reread everything for the next loop under the lock
        curSequence = sequence
        curSlots = slots
    }
```

手推一次：从 `sequence=0` 开始，A 写入值 1，把序列置为 1 后离开锁。B 写入 2，看见奇数，把序列从 1 改到 3 返回。A 通知完发现 3 与本轮记下的 1 不同，再通知一轮；没有其他写入，就以 4 结束。B 不必另起一轮并发通知，慢收集者也不因此保证看见 1。

为什么不一直持锁通知？恢复的代码可能立刻运行并重新读写状态，扩大临界区会放大重入与等待。这里的代价是可能多扫一轮订阅槽。`sequence=4` 不代表业务发了四个值；相等值在更早的分支就返回了。

## 设计模式与取舍

观察者模型加当前状态槽。它很适合渲染最终画面；若每一笔操作都要确认，需要队列、持久记录或明确的消费协议，而不是强迫状态流模拟历史。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 状态归约与发送外部副作用分开。 |
| OCP | 通过 map 等操作扩展显示，不改状态容器。 |
| LSP | 把冷流换成热流会改变重订阅语义。 |
| ISP | 对外给 StateFlow，内部保留 MutableStateFlow。 |
| DIP | UI 依赖状态契约，不直接操作网络层。 |
| LoD | 不要暴露可从外部修改的嵌套集合。 |

## 易混点与验证

- **SharedFlow 与可靠队列**：replay=0 且没订阅者时不会留给未来订阅者，extraBufferCapacity 不是离线信箱。
- **collectLatest 与状态合并**：前者取消上个处理块，后者可能根本没交付中间值。
- **验证**：运行实验，让订阅者处理 A 时挂起，按 B、A、C 写入后再释放。分开记录写端和读端，别用 sleep 猜执行顺序。

[闭卷练习 07](../exercises/07-state-flow.md) · ← [06 Job：一个子任务失败，谁要陪它结束](06-job.md) · [内容目录](../CONTENTS.md) · [37 Channel 与 SharedFlow：发成功怎么还能丢](37-channel.md) →
