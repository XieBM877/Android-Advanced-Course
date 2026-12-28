# 05 · suspend：回调先到和后到为何都能继续

← [04 apply、let 与 lazy：谁返回谁，谁保存结果](04-kotlin-functions.md) · [内容目录](../CONTENTS.md) · [36 Java 反射与 Kotlin 字节码：泛型去哪了](36-jvm-abi.md) →

> **本课目标**：用返回值、挂起标记和 resumeWith 解释两种时序。在仓库根目录运行 `python3 tools/study.py show 05` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

一个 `suspend` 函数有时在原栈直接返回，有时稍后从回调继续。不要预设“暂停了线程”。真正保存的是剩余计算需要的状态，而线程可以去做别的事。

> **源码范围**：Kotlin/JVM stdlib 2.1.10。

## 先走调用链

```text
调用协程：suspendCoroutine → 建 SafeContinuation → 注册回调 → getOrThrow
快路径：回调先 resume → 缓存结果 → getOrThrow 直接取出
慢路径：先标为 COROUTINE_SUSPENDED → 原栈返回 → 回调 resumeWith → delegate → 状态机
```

```mermaid
sequenceDiagram
    participant A as 调用方
    participant B as SafeContinuation
    participant C as 异步回调
    participant D as 状态机
    A->>B: 注册期间可能同步回调
    B-->>A: 早到结果直接返回
    A->>B: 另一轮先标记已挂起
    C->>B: 稍后 resumeWith
    B->>D: 恢复后续计算
```

## 对着源码推演

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/coroutines/SafeContinuationJvm.kt:35-45`

```kotlin
// 导读：CAS 竞争的是本次挂起点的决定权。先到的结果只存起来，已挂起才委托恢复。
public actual override fun resumeWith(result: Result<T>) {
    while (true) { // lock-free loop
        val cur = this.result // atomic read
        when {
            cur === UNDECIDED -> if (RESULT.compareAndSet(this, UNDECIDED, result.value)) return
            cur === COROUTINE_SUSPENDED -> if (RESULT.compareAndSet(this, COROUTINE_SUSPENDED, RESUMED)) {
                delegate.resumeWith(result)
                return
            }
            else -> throw IllegalStateException("Already resumed")
        }
```

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/coroutines/SafeContinuationJvm.kt:50-59`

```kotlin
// 导读：先读到 UNDECIDED 还不够，回调可能在读与写之间到达；失败要重读。
internal actual fun getOrThrow(): Any? {
    var result = this.result // atomic read
    if (result === UNDECIDED) {
        if (RESULT.compareAndSet(this, UNDECIDED, COROUTINE_SUSPENDED)) return COROUTINE_SUSPENDED
        result = this.result // reread volatile var
    }
    return when {
        result === RESUMED -> COROUTINE_SUSPENDED // already called continuation, indicate COROUTINE_SUSPENDED upstream
        result is Result.Failure -> throw result.exception
        else -> result // either COROUTINE_SUSPENDED or data
```

手推两条线。同步缓存命中：`UNDECIDED → 值 42`，注册返回后直接取 42，不再次回调外层。异步命中：`UNDECIDED → COROUTINE_SUSPENDED → RESUMED`，结果经 delegate 交出去。第二次 resume 命中非法分支，不会多返回一次。如果双方同时竞争，原子转换防止两条线都把后续代码跑一遍。

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/coroutines/jvm/internal/ContinuationImpl.kt:31-39`

```kotlin
// 导读：invokeSuspend 再次挂起时立刻退出；普通返回与抛错被包装成不同的 Result。
val outcome: Result<Any?> =
    try {
        val outcome = invokeSuspend(param)
        if (outcome === COROUTINE_SUSPENDED) return
        Result.success(outcome)
    } catch (exception: Throwable) {
        Result.failure(exception)
    }
releaseIntercepted() // this state machine instance is terminating
```

从 Java 视角可以用 `Object read(Continuation<? super String> next)` 理解 JVM 降低后的形状（示意，不是实际反编译）。返回 Object 是为了容纳结果或特殊标志；编译器把跨挂起点要用的局部量保存在状态机中。恢复时由 label 决定从哪里继续，底层循环还会向上交付完成结果。**调用回调的线程**不必是**执行后续业务的线程**，拦截后的 continuation 可以重新调度。

`suspendCoroutine` 本身不是取消协议。可取消的一次性 API 通常用 `suspendCancellableCoroutine`，注册取消清理，并保证重复回调、注册与取消竞态下资源只交付或释放一次；多次发值应换流模型。

### 三层 suspend 调用怎样把一个失败交回最外层？

假设 `render → load → read` 三层都需要在挂起点之后做事，因而各自有状态机。不要把暂停理解成 JVM 栈一直停在 `read` 上：挂起时这段同步栈可以返回，跨挂起点需要的状态由对象与 `completion` 链保存。

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/coroutines/jvm/internal/ContinuationImpl.kt:40-48`

```kotlin
// 导读：当前状态机确实完成后才释放拦截资源。下一层仍是 BaseContinuationImpl 时更新循环变量，遇到别的实现才从接口交出去。
if (completion is BaseContinuationImpl) {
    // unrolling recursion via loop
    current = completion
    param = outcome
} else {
    // top-level completion reached -- invoke and return
    completion.resumeWith(outcome)
    return
}
```

1. `read` 回调给出数据，`invokeSuspend` 执行后半段。若又遇到一个真实挂起点，前文第 34 行直接返回，**此时不能向 load 报完成**。
2. 若后半段抛解析异常，前文的 catch 把失败装进 Result。这里的 `param` 是下一层恢复的输入，不是整个页面的最终状态。
3. 若 load 的挂起调用在 `try` 内，恢复时可以处理异常并返回缓存值；render 接到的就可能是成功。若没有恢复策略，失败继续上交。

循环展开的是连续完成时的递归，不表示每次都切换线程。与 [36 的字节码](36-jvm-abi.md) 对照，纯尾调用可以没有独立一层；以上三层是刻意写出后续逻辑的例子。

## 设计模式与取舍

把 callback 接到 suspend 是 Adapter；Continuation 是剩余计算的载体。这里的状态迁移是真实机制，不必声称每个状态都是 GoF State 子类。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 桥接层只管结果、失败与注销。 |
| OCP | 新增回调源时复用统一的挂起接口。 |
| LSP | 实现必须遵循一次完成约定。 |
| ISP | 单次结果接口不承担持续订阅。 |
| DIP | 上层依赖 suspend 函数而非 SDK 回调类。 |
| LoD | 业务层不检查编译器生成的 label。 |

## 易混点与验证

- **挂起与阻塞**：在 suspend 函数里调用 `Thread.sleep` 依旧会占着线程。
- **resume 与立刻执行**：恢复可能被 dispatcher 排队；本课 SafeContinuation 的细节不能直接套到所有 kotlinx 原语。
- **验证**：运行实验，比较立即 resume 与保存 continuation 后再 resume 的日志顺序。观察回调注册返回与后续业务的相对位置。

[闭卷练习 05](../exercises/05-continuation.md) · ← [04 apply、let 与 lazy：谁返回谁，谁保存结果](04-kotlin-functions.md) · [内容目录](../CONTENTS.md) · [36 Java 反射与 Kotlin 字节码：泛型去哪了](36-jvm-abi.md) →
