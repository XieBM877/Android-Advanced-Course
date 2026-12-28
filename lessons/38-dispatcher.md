# 38 · withContext 与 Main.immediate：在哪个栈恢复

← [37 Channel 与 SharedFlow：发成功怎么还能丢](37-channel.md) · [内容目录](../CONTENTS.md) · [08 Handler：post 到底把什么交给了谁](08-handler.md) →

> **本课目标**：拆清调度器选择、原地执行、取消和回切。在仓库根目录运行 `python3 tools/study.py show 38` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

同一行 `launch` 有时在函数返回前就更新了 UI，有时晚一轮。原因不止线程切换，还包括是否允许在当前调用栈内执行。逻辑顺序不能只靠看线程名。

> **源码范围**：kotlinx.coroutines 1.10.2、coroutines-android 1.10.2。

## 先走调用链

```text
withContext → 合成上下文并检查取消 → 完全相同、相同拦截器或 DispatchedCoroutine 三路
HandlerContext.isDispatchNeeded → 必要时 Handler.post ⇢ Looper → Runnable → 恢复后续
```

```mermaid
sequenceDiagram
    participant A as 调用者
    participant B as withContext
    participant C as Dispatcher
    participant D as Handler
    participant E as Looper
    participant F as 任务
    A->>B: 合成 Context 并检查 Job
    B->>C: 是否需要调度
    C->>D: 需要时 post
    D->>E: 入队
    E->>F: 执行并恢复
    F-->>A: 结果沿原上下文返回
```

## 对着源码推演

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/Builders.common.kt:151-158`

```kotlin
// 导读：上下文对象完全相同时直接尝试启动。此处仍可能在业务挂起点返回标记。
val newContext = oldContext.newCoroutineContext(context)
// always check for cancellation of new context
newContext.ensureActive()
// FAST PATH #1 -- new context is the same as the old one
if (newContext === oldContext) {
    val coroutine = ScopeCoroutine(newContext, uCont)
    return@sc coroutine.startUndispatchedOrReturn(coroutine, block)
}
```

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/Builders.common.kt:161-171`

```kotlin
// 导读：拦截器相同但上下文不同，要安装相应上下文；换拦截器才进入另一条调度路径。
if (newContext[ContinuationInterceptor] == oldContext[ContinuationInterceptor]) {
    val coroutine = UndispatchedCoroutine(newContext, uCont)
    // There are changes in the context, so this thread needs to be updated
    withCoroutineContext(coroutine.context, null) {
        return@sc coroutine.startUndispatchedOrReturn(coroutine, block)
    }
}
// SLOW PATH -- use new dispatcher
val coroutine = DispatchedCoroutine(newContext, uCont)
block.startCoroutineCancellable(coroutine, coroutine)
coroutine.getResult()
```

**源码 · kotlinx-coroutines-android:1.10.2**　`coandroid!HandlerDispatcher.kt:129-137`

```kotlin
// 导读：普通 Main 与 Main.immediate 的差别在是否允许同 Looper 跳过额外投递，不是两条主线程。
override fun isDispatchNeeded(context: CoroutineContext): Boolean {
    return !invokeImmediately || Looper.myLooper() != handler.looper
}

override fun dispatch(context: CoroutineContext, block: Runnable) {
    if (!handler.post(block)) {
        cancelOnRejection(context, block)
    }
}
```

设在主线程普通点击栈，依次写 log A、`scope.launch(Dispatchers.Main.immediate){ log B }`、log C。上下文活跃且没有需要排队的嵌套事件循环时可见 A B C；普通 Main 经 post 一般 A C B。把 `loading=true` 放在 launch 后面可能把同步完成刚清掉的状态又置回去。更深的嵌套还可能由内部事件循环防止栈无限增长，别把 immediate 当无条件递归。

**源码 · kotlinx-coroutines-android:1.10.2**　`coandroid!HandlerDispatcher.kt:158-161`

```kotlin
// 导读：post 被关闭的 Handler 拒绝，先取消上下文再安排清理机会，不是自动把正常 UI 工作搬到 IO。
private fun cancelOnRejection(context: CoroutineContext, block: Runnable) {
    context.cancel(CancellationException("The task was rejected, the handler underlying the dispatcher '${toString()}' was closed"))
    Dispatchers.IO.dispatch(context, block)
}
```

切到另一 dispatcher 再返回时，原上下文若已取消，结果可能被丢弃。不要在 worker 中打开资源、指望一定能回主线程才 close，优先在产生端 `use` 并交付值。Java Handler.post 永远是显式投递；Kotlin 的立即路径还要看上下文。

### withContext 切走以后，为什么不一定真的挂起了调用方？

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/Builders.common.kt:253-265`

```kotlin
// 导读：在更换 dispatcher 的路径上，计算完成和调用端取结果可能竞速。先完成时无需再恢复一次；已决定挂起才向被拦截的调用方恢复。
override fun afterResume(state: Any?) {
    if (tryResume()) return // completed before getResult invocation -- bail out
    // Resume in a cancellable way because we have to switch back to the original dispatcher
    uCont.intercepted().resumeCancellableWith(recoverResult(state, uCont))
}

internal fun getResult(): Any? {
    if (trySuspend()) return COROUTINE_SUSPENDED
    // otherwise, onCompletionInternal was already invoked & invoked tryResume, and the result is in the state
    val state = this.state.unboxState()
    if (state is CompletedExceptionally) throw state.cause
    @Suppress("UNCHECKED_CAST")
    return state as T
```

设 T0 负责 `getResult()`，T1 执行工作块。T1 比 T0 先完成时可先决定 RESUMED，T0 随后直接取结果；若 T0 先决定 SUSPENDED，就先返回标志，T1 完成后再按原上下文恢复。和第 05 课 SafeContinuation 类似的是“只能交付一次”，但这里是 `DispatchedCoroutine` 自己的决定状态，不能把两个源码行号互换。

**源码 · kotlinx-coroutines-android:1.10.2**　`coandroid!HandlerDispatcher.kt:139-147`

```kotlin
// 导读：在 Android 的延迟恢复路径，取消处理器捕获的正是先前 postDelayed 的同一个 block。这也是第 08 课回调身份规则的实际使用例。
override fun scheduleResumeAfterDelay(timeMillis: Long, continuation: CancellableContinuation<Unit>) {
    val block = Runnable {
        with(continuation) { resumeUndispatched(Unit) }
    }
    if (handler.postDelayed(block, timeMillis.coerceAtMost(MAX_DELAY))) {
        continuation.invokeOnCancellation { handler.removeCallbacks(block) }
    } else {
        cancelOnRejection(continuation.context, block)
    }
```

`Main.immediate` 是进入时能否直接执行的策略，不会把一个正延时的 `delay` 变成同步调用。已经出队后 removeCallbacks 不再是可靠的唯一保护，后续还要遵循取消和结果归属协议。

## 设计模式与取舍

Dispatcher 把上下文策略适配为具体执行机制。少一次投递可能降低延迟，却增加重入风险，调用点要能接受两种时序。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 调度与业务状态机分离。 |
| OCP | 测试可注入排队与立即执行两种策略。 |
| LSP | 调用契约明确是否可能同步回调。 |
| ISP | 只需要切换策略就传 dispatcher 而非整个页面。 |
| DIP | 不要在仓库硬编码主线程依赖。 |
| LoD | 业务不依赖内部事件循环的深度。 |

## 易混点与验证

- **同 dispatcher 与同线程**：共享池可以换线程；不同 dispatcher 也可能落在同一物理线程。
- **取消与资源回收**：回调不会交付不代表上游没创建资源。
- **验证（设备）**：在主线程和 worker 各记录 A、B、C 及 tid，比较 Main、Main.immediate、已有排队任务及同步返回缓存。

[闭卷练习 38](../exercises/38-dispatcher.md) · ← [37 Channel 与 SharedFlow：发成功怎么还能丢](37-channel.md) · [内容目录](../CONTENTS.md) · [08 Handler：post 到底把什么交给了谁](08-handler.md) →
