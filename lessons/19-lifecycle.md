# 19 · LifecycleRegistry 与 repeatOnLifecycle：何时重新收集

← [50 OkHttp 5 Fast Fallback 与 HTTP/2 流控](50-okhttp5.md) · [内容目录](../CONTENTS.md) · [20 ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](20-view-model.md) →

> **本课目标**：把 06、07 的协程图接到生命周期状态机。在仓库根目录运行 `python3 tools/study.py show 19` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

列表切到后台再回来，为什么又发一次请求？先把 owner 的**状态**、通知的**事件**、收集工作的 **Job** 分开。`repeatOnLifecycle` 重启的是代码块，不是把旧协程冻结后解冻。

> **源码范围**：Lifecycle 2.8.7。JVM 实验用真实 LifecycleRegistry 和受控执行器；不是实机页面回调。

## 先走调用链

```text
主线程：LifecycleRegistry.handleLifecycleEvent → moveToState → sync → backwardPass 或 forwardPass → dispatchEvent
STARTED 门槛：ON_START → launch 收集；ON_STOP → cancel；再次 ON_START → 新 Job
ON_DESTROY 或外层取消 → 结束等待 → finally 清理观察者
```

```mermaid
sequenceDiagram
    participant A as Owner
    participant B as Registry
    participant C as 重复任务
    A->>B: 进入 STARTED
    B->>C: 启动新 Job
    A->>B: ON_STOP
    B->>C: 取消并清理
    A->>B: 再次 ON_START
    B->>C: 前轮清理后重新开始
```

## 对着源码推演

**源码 · lifecycle-runtime-android:2.8.7**　`lc!jvmMain/androidx/lifecycle/LifecycleRegistry.jvm.kt:286-295`

```kotlin
// 导读：以 owner 当前目标状态为准，比较观察者两端。回调可能重入，不能只循环一次就假设同步完毕。
while (!isSynced) {
    newEventOccurred = false
    if (state < observerMap.eldest()!!.value.state) {
        backwardPass(lifecycleOwner)
    }
    val newest = observerMap.newest()
    if (!newEventOccurred && newest != null && state > newest.value.state) {
        forwardPass(lifecycleOwner)
    }
}
```

`ON_PAUSE` 把 RESUMED 降到 STARTED，还没低于 STARTED；`ON_STOP` 才回 CREATED。后来注册的观察者也要追赶当前状态，不是等待下一次事件才开始。正常上行按添加方向推进，下行从较新观察者反向处理。回调中若再改变状态，`newEventOccurred` 令这一轮重新判断。

**源码 · lifecycle-runtime-android:2.8.7**　`lc!jvmMain/androidx/lifecycle/LifecycleRegistry.jvm.kt:317-322`

```kotlin
// 导读：观察者的内部状态在回调前先取较低者，回调后才确认目标，避免重入时提前越级。
fun dispatchEvent(owner: LifecycleOwner?, event: Event) {
    val newState = event.targetState
    state = min(state, newState)
    lifecycleObserver.onStateChanged(owner!!, event)
    state = newState
}
```

**源码 · lifecycle-runtime-android:2.8.7**　`lc!commonMain/androidx/lifecycle/RepeatOnLifecycle.kt:100-113`

```kotlin
// 导读：根据目标算上、下边界。Mutex 让同一次 repeat 调用的前后两轮不会并行执行 block。
val startWorkEvent = Lifecycle.Event.upTo(state)
val cancelWorkEvent = Lifecycle.Event.downFrom(state)
val mutex = Mutex()
observer = LifecycleEventObserver { _, event ->
    if (event == startWorkEvent) {
        // Launch the repeating work preserving the calling context
        launchedJob = this@coroutineScope.launch {
            // Mutex makes invocations run serially,
            // coroutineScope ensures all child coroutines finish
            mutex.withLock {
                coroutineScope {
                    block()
                }
            }
```

**源码 · lifecycle-runtime-android:2.8.7**　`lc!commonMain/androidx/lifecycle/RepeatOnLifecycle.kt:117-123`

```kotlin
// 导读：STOP 取消本轮，DESTROY 恢复外层等待。取消请求发出并不表示 finally 已完成。
if (event == cancelWorkEvent) {
    launchedJob?.cancel()
    launchedJob = null
}
if (event == Lifecycle.Event.ON_DESTROY) {
    cont.resume(Unit)
}
```

教学用法（在 Fragment.onViewCreated 为该轮 View 注册一次）：

```kotlin
viewLifecycleOwner.lifecycleScope.launch {
    viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) {
        launch { vm.ui.collect(::render) }      // 两个长期收集器各自启动
        launch { vm.badges.collect(::badge) }   // 否则可能等不到第一条流结束
    }
}
```

监听生命周期的部分切到主线程，工作块保留调用 scope 的上下文；本例为 UI scope。若 `ui` 是冷流且构建体发请求，每次再进 START 都可能重发；若是长期共享的 StateFlow，新收集只需当前值。Java LifecycleEventObserver 同样可见事件，但手动管理订阅就要自己实现取消、串行和清理。

### 在 A 的 ON_START 里注册 B，B 会立刻超过 A 吗？

注册不是简单地把函数塞进列表。`LifecycleRegistry` 既有 owner 的目标，也为每个观察者保留一个独立状态。若注册发生在回调里，registry 的 state 可能已经是 STARTED，而 A 还在从 CREATED 过渡。

**源码 · lifecycle-runtime-android:2.8.7**　`lc!jvmMain/androidx/lifecycle/LifecycleRegistry.jvm.kt:159-165`

```kotlin
// 导读：取目标、已有相邻观察者和当前父回调状态中适用的最小值，防止新观察者提前越过当前分发边界。
private fun calculateTargetState(observer: LifecycleObserver): State {
    val map = observerMap.ceil(observer)
    val siblingState = map?.value?.state
    val parentState =
        if (parentStates.isNotEmpty()) parentStates[parentStates.size - 1] else null
    return min(min(state, siblingState), parentState)
}
```

**源码 · lifecycle-runtime-android:2.8.7**　`lc!jvmMain/androidx/lifecycle/LifecycleRegistry.jvm.kt:190-201`

```kotlin
// 导读：每次只向上走一个事件。回调可能再次注册或删除观察者，因此发完要重新算目标，而不是复用一次读到的值。
val isReentrance = addingObserverCounter != 0 || handlingEvent
var targetState = calculateTargetState(observer)
addingObserverCounter++
while (statefulObserver.state < targetState && observerMap.contains(observer)
) {
    pushParentState(statefulObserver.state)
    val event = Event.upFrom(statefulObserver.state)
        ?: throw IllegalStateException("no event up from ${statefulObserver.state}")
    statefulObserver.dispatchEvent(lifecycleOwner, event)
    popParentState()
    // mState / subling may have been changed recalculate
    targetState = calculateTargetState(observer)
```

假设 A 是唯一旧观察者，且回调没有其他改动：

| 时点 | owner 目标 | A 已确认 | B 能走到哪里 |
|---|---|---|---|
| A 正在处理 ON_START | STARTED | CREATED | 新建时 INITIALIZED，先补 ON_CREATE |
| A 的回调返回 | STARTED | STARTED | 后续向前遍历再让 B 收到 ON_START |
| owner 收到 ON_STOP | CREATED | 等待下降 | 反向遍历先下调较新的 B |

这里 `parentStates` 记录嵌套分发的上限，不是 Fragment 的父子层级。若 A 内部已经请求降到更低状态，应回到 `newEventOccurred` 重新推演，不能照抄表中后两行。`repeatOnLifecycle` 的重新启动正是建立在这些事件到达的时机上。

**实测**：运行 `python3 labs/run.py lifecycle`。在 AndroidX 2.8.7 上，A 的 onStart 内部添加 B，先观察到 B 的 ON_CREATE，再从 addObserver 返回，然后才有 B 的 ON_START。下降顺序是 B、A。实验手动驱动 registry，不验证系统什么时候发事件。

## 设计模式与取舍

LifecycleRegistry 是带状态追赶的 Observer，repeat 把事件适配为结构化任务边界。相比 onStart 直接 launch，取消逻辑集中；代价是块必须容许多次启动。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | owner 报状态，收集器管订阅，仓库管数据。 |
| OCP | 增加 observer 不改 owner 的事件生成。 |
| LSP | 自定义 owner 要按合法顺序驱动状态。 |
| ISP | 收集入口只要 Lifecycle，不必整只 Activity。 |
| DIP | 把上游流注入页面，便于模拟重订阅。 |
| LoD | 无需查询全部页面栈来决定本 View 是否活跃。 |

## 易混点与验证

- **互斥与去重**：Mutex 是一次 repeat 内部的；重复注册两次会有两把锁。
- **可见与可交互**：STARTED、RESUMED 门槛不同，先按业务选；不能笼统说“后台就取消”。
- **验证（设备）**：给每轮 block 生成序号，记录开始、finally 和网络入口。分别做 pause/resume 与 stop/start，再以冷流、共享流对照。

[闭卷练习 19](../exercises/19-lifecycle.md) · ← [50 OkHttp 5 Fast Fallback 与 HTTP/2 流控](50-okhttp5.md) · [内容目录](../CONTENTS.md) · [20 ViewModel 与 SavedStateHandle：旋转和杀进程差在哪](20-view-model.md) →
