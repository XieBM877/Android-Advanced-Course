# 37 · Channel 与 SharedFlow：发成功怎么还能丢

← [07 Flow 与 StateFlow：为什么 UI 跳过了中间值](07-state-flow.md) · [内容目录](../CONTENTS.md) · [38 withContext 与 Main.immediate：在哪个栈恢复](38-dispatcher.md) →

> **本课目标**：分别证明竞争消费、广播、背压和取消边界。在仓库根目录运行 `python3 tools/study.py show 37` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

支付成功时页面恰好 STOP，`tryEmit` 返回 true，回来却没有提示。成功的意思到底是“接受本次调用”，还是“某人处理完”？这是选择事件机制的第一道题。

> **源码范围**：kotlinx.coroutines 1.10.2。

## 先走调用链

```text
SharedFlow.tryEmit → tryEmitLocked → 无收集者分支或有订阅者的溢出策略
Channel.trySend → 容量与等待者检查 → 对接接收方、进入缓冲或返回失败
```

```mermaid
sequenceDiagram
    participant A as 发布者
    participant B as SharedFlow
    participant C as 页面
    participant D as Channel
    participant E as 工人甲
    participant F as 工人乙
    A->>B: 无订阅时发 A，replay 为零
    B-->>A: true 但不保留 A
    C->>B: 开始收集，只见后续
    A->>D: 投递一个任务
    D->>E: 交给一个接收者
    F->>D: 等待下一项
```

## 对着源码推演

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/SharedFlow.kt:424-434`

```kotlin
// 导读：没人收集时先分流。有慢订阅者、缓冲已满时，DROP_LATEST 也可能返回 true。
private fun tryEmitLocked(value: T): Boolean {
    // Fast path without collectors -> no buffering
    if (nCollectors == 0) return tryEmitNoCollectorsLocked(value) // always returns true
    // With collectors we'll have to buffer
    // cannot emit now if buffer is full & blocked by slow collectors
    if (bufferSize >= bufferCapacity && minCollectorIndex <= replayIndex) {
        when (onBufferOverflow) {
            BufferOverflow.SUSPEND -> return false // will suspend
            BufferOverflow.DROP_LATEST -> return true // just drop incoming
            BufferOverflow.DROP_OLDEST -> {} // force enqueue & drop oldest instead
        }
```

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/flow/SharedFlow.kt:447-453`

```kotlin
// 导读：无人时只为 replay 保留历史；extraBufferCapacity 不是离线邮箱。
private fun tryEmitNoCollectorsLocked(value: T): Boolean {
    assert { nCollectors == 0 }
    if (replay == 0) return true // no need to replay, just forget it now
    enqueueLocked(value) // enqueue to replayCache
    bufferSize++ // value was added to buffer
    // drop oldest from the buffer if it became more than replay
    if (bufferSize > replay) dropOldestLocked()
```

假设 replay=1、extraBufferCapacity=10。无人订阅期间 A、B、C 连发，后来者只收到 C。换 replay=0，三次 tryEmit 都可成功，却没有一个值留给后来者。有订阅者时 SUSPEND 让 emit 可挂起，tryEmit 则可能返回 false；两者都不是处理完成的回执。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/channels/BufferedChannel.kt:183-191`

```kotlin
// 导读：非挂起发送不等待未来接收者。先区分失败、关闭与真正接手，不可只忽略返回值。
override fun trySend(element: E): ChannelResult<Unit> {
    // Do not try to send the element if the plain `send(e)` operation would suspend.
    if (shouldSendSuspend(sendersAndCloseStatus.value)) return failure()
    // This channel either has waiting receivers or is closed.
    // Let's try to send the element!
    // The logic is similar to the plain `send(e)` operation, with
    // the only difference that we install `INTERRUPTED_SEND` in case
    // the operation decides to suspend.
    return sendImpl( // <-- this is an inline function
```

Channel 中同一元素通常交给一个接收者，而 SharedFlow 面向多个订阅者。容量 0 的 rendezvous 没有普通缓存；无接收者时 trySend 失败，调用者仍拥有该元素，不能指望 onUndeliveredElement 帮所有失败路径收尾。即便接收成功，处理者也可能在落库前取消。Java 的 BlockingQueue.take 阻塞线程，协程 receive 允许挂起，这个差别不能靠接口名看出来。

选择表：只看最新结果用 StateFlow；瞬时多方通知用 SharedFlow；竞争领取工作可用 Channel；必须跨进程死亡恢复的操作用持久记录、幂等 ID 和确认状态，流只是唤醒订阅者。

### trySend 失败后重试，究竟应该等还是直接停？

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/channels/BufferedChannel.kt:197-207`

```kotlin
// 导读：本版本把成功、当前无法立即投递、通道已经关闭分别编码。只判断 isFailure 会把临时背压和永久关闭混在一起。
    onRendezvousOrBuffered = { success(Unit) },
    // On suspension, the `INTERRUPTED_SEND` token has been installed,
    // and this `trySend(e)` must fail. According to the contract,
    // we do not need to call the [onUndeliveredElement] handler.
    onSuspend = { segm, _ ->
        segm.onSlotCleaned()
        failure()
    },
    // If the channel is closed, return the corresponding result.
    onClosed = { closed(sendException) }
)
```

手推 `Channel<Int>(capacity = 1)`，默认溢出策略，无并发接收者：

| 操作 | 结果 | 通道里还能取什么 |
|---|---|---|
| `trySend(7)` | 成功 | 7 |
| `trySend(8)` | 失败但未关闭 | 仍然是 7，8 未移交 |
| `close()` 再 `trySend(9)` | 失败且已关闭 | 7 仍可被消费 |
| 第一次与第二次 `receiveCatching` | 先得到 7，再观察关闭 | 空 |

把普通关闭改成取消，就不能靠排空这条路径交接剩余资源。把数据结构改成 `MutableSharedFlow(replay=0, extraBufferCapacity=1)`，无人订阅时两次 tryEmit 又都可能返回 true，未来订阅者却收不到它们。实验先让接收端确定不存在，再投递，比用随机 delay 更能排除时序干扰。

## 设计模式与取舍

广播与生产者消费者是不同模型。引入缓冲能吸收短突发，但长期生产速率超过消费速率时只能等待、丢弃或把压力移到别处。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分离接收、处理和确认。 |
| OCP | 溢出策略与业务优先级独立配置。 |
| LSP | 不能把广播换成竞争消费而不改契约。 |
| ISP | 发送端只暴露 SendChannel 或提交方法。 |
| DIP | 业务依赖投递保证而非具体缓冲类。 |
| LoD | UI 不读内部队列下标判断是否可靠。 |

## 易混点与验证

- **replay 与慢消费者缓冲**：前者还影响新订阅者，后者主要缓解已有订阅者落后。
- **close 与 cancel**：正常关闭可保留已入队元素供消费；取消用于终止，资源释放需另行验证。
- **验证**：用第 19 课 START/STOP 切换订阅窗口，记录发送返回值、实际收到和业务确认三条时间线。

[闭卷练习 37](../exercises/37-channel.md) · ← [07 Flow 与 StateFlow：为什么 UI 跳过了中间值](07-state-flow.md) · [内容目录](../CONTENTS.md) · [38 withContext 与 Main.immediate：在哪个栈恢复](38-dispatcher.md) →
