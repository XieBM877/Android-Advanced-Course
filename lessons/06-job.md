# 06 · Job：一个子任务失败，谁要陪它结束

← [36 Java 反射与 Kotlin 字节码：泛型去哪了](36-jvm-abi.md) · [内容目录](../CONTENTS.md) · [07 Flow 与 StateFlow：为什么 UI 跳过了中间值](07-state-flow.md) →

> **本课目标**：根据父子图推导取消、等待和异常传播。在仓库根目录运行 `python3 tools/study.py show 06` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

同一页同时加载头像和列表，头像失败为什么把列表也取消了？先画直接父子边，再看异常的种类。`async` 返回 Deferred，并不天然隔离失败。

> **源码范围**：kotlinx.coroutines 1.10.2。

## 先走调用链

```text
子协程异常 → JobSupport.cancelParent → ChildHandle → 父 Job.childCancelled
普通父 Job → cancelImpl → 通知其他子任务 → 等子任务结束 → 完成
监督父 Job → 不因直接子任务失败而取消自身；父主动取消仍可向下传递
```

```mermaid
sequenceDiagram
    participant A as 子任务乙
    participant B as 普通父任务
    participant C as 子任务甲
    participant D as 调用者
    participant E as 监督父任务
    A->>B: 上报非取消异常
    B->>C: 请求取消
    C-->>B: 完成清理
    B-->>D: 传播失败
    A->>E: 另一种策略可隔离直接子任务失败
```

## 对着源码推演

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/JobSupport.kt:680-683`

```kotlin
// 导读：CancellationException 走正常取消语义；其他故障先尝试取消父，再判断处理责任。
public open fun childCancelled(cause: Throwable): Boolean {
    if (cause is CancellationException) return true
    return cancelImpl(cause) && handlesException
}
```

设 `coroutineScope` 里 A 正在 `delay`，B 抛 `IOException`。普通父进入取消过程，A 在可取消挂起点退出并运行 finally。等子任务收尾后，scope 的调用者才能观察到这次失败。`try { launch { ... } }` 只包围 builder 调用，通常抓不到稍后发生的异常；处理边界放在子任务内部或整个 scope 外部。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/Supervisor.kt:60-62`

```kotlin
// 导读：监督策略拒绝把直接子任务失败当成自身失败；false 不表示错误已被消费。
private class SupervisorJobImpl(parent: Job?) : JobImpl(parent) {
    override fun childCancelled(cause: Throwable): Boolean = false
}
```

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/Supervisor.kt:64-69`

```kotlin
// 导读：supervisorScope 用的也是这一条规则，检查的是直接父节点。
private class SupervisorCoroutine<in T>(
    context: CoroutineContext,
    uCont: Continuation<T>
) : ScopeCoroutine<T>(context, uCont) {
    override fun childCancelled(cause: Throwable): Boolean = false
}
```

在 `supervisorScope` 里两个直接 `async` 互不连坐；但 `await()` 仍重新抛错。如果让错误逃出 scope 的主体，主体失败又会取消剩余子任务。监督下 `launch` 的未处理异常需要自己的处理路径。`CoroutineExceptionHandler` 不是让失败协程继续跑的 try/catch。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/JobSupport.kt:934-938`

```kotlin
// 导读：父主体返回不是最终完成。这里会先给未结束子任务登记等待。
val child = list.nextChild()
if (child != null && tryWaitForChild(finishing, child, proposedUpdate))
    return COMPLETING_WAITING_CHILDREN
// turns out, there are no children to await, so we close the list.
list.close(LIST_CHILD_PERMISSION)
```

后文还有关闭子列表后再次查找的步骤，防止检查期间新增孩子。`cancel()` 发请求，`join()` 等结束，`cancelAndJoin()` 才合并两步。CPU 循环要主动 `ensureActive()` 或提供可取消挂起点；普通 Java 阻塞 API 需要自己的中断或取消方案。

### 为什么 catch 放在 await 旁边仍救不回兄弟任务？

对比两个父子图，只改一个地方：把 A、B 的**直接父级**从 `coroutineScope` 换成 `supervisorScope`。B 是 `async`，错误已被储存在 Deferred 中；这不代表父子关系停止生效。

**源码 · kotlinx-coroutines-core-jvm:1.10.2**　`co!commonMain/JobSupport.kt:344-352`

```kotlin
// 导读：没有有效父句柄时直接按取消类型处理。存在父句柄时先调用 parent.childCancelled，不能把逻辑或右侧的取消判断当作阻断上报。
val isCancellation = cause is CancellationException
val parent = parentHandle
// No parent -- ignore CE, report other exceptions.
if (parent === null || parent === NonDisposableHandle) {
    return isCancellation
}

// Notify parent but don't forget to check cancellation
return parent.childCancelled(cause) || isCancellation
```

| 时点 | 普通父 | 监督父 |
|---|---|---|
| A 挂起，B 抛 IOException | 失败先使父进入取消，继而取消 A | 直接父不因 B 的失败而失败 |
| 主体从 B.await 收到异常并捕获 | 捕获不是“撤销父取消”，后续挂起还会检查 Job | 若在主体内处理好异常，可以继续等 A |
| 让异常逃出主体 | 整个作用域失败 | 这回失败的是主体自身，也会取消 A |

再看这一方法开头的 `isScopedCoroutine` 特判（338 行）：作用域构建器本身的异常由调用栈恢复给调用者，不能把所有上下行都简化成“无条件递归 cancelParent”。诊断时给出 Job 的直接父级、异常类别与抛出位置，再决定在哪里降级。

## 设计模式与取舍

Job 树有 Composite 式的层次；监督通过覆写传播钩子改变策略。隔离故障的代价是每条独立任务都要明确错误出口。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 区分任务失败处理与父级生存策略。 |
| OCP | 用监督边界替换连带取消策略。 |
| LSP | 不同父类型不能偷偷改变上层承诺的失败语义。 |
| ISP | 只需等待的代码不必获得整个 CoroutineScope。 |
| DIP | 注入有明确所有者的 scope，避免全局任务。 |
| LoD | 页面不应直接管理孙任务链表。 |

## 易混点与验证

- **join 与 await**：前者等待完成，不返回失败结果；等待者自身被取消仍可能抛取消异常。后者还取结果。
- **取消与业务错误**：广泛 catch 或 `runCatching` 可能吞掉取消，通常应重新抛出 CancellationException。
- **验证**：给 A 的 finally、B 的 throw 和 scope 外 catch 各打点。让 A 先发“已启动”信号，避免把没开始误判成没清理。

[闭卷练习 06](../exercises/06-job.md) · ← [36 Java 反射与 Kotlin 字节码：泛型去哪了](36-jvm-abi.md) · [内容目录](../CONTENTS.md) · [07 Flow 与 StateFlow：为什么 UI 跳过了中间值](07-state-flow.md) →
