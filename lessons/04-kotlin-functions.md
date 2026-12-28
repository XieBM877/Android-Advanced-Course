# 04 · apply、let 与 lazy：谁返回谁，谁保存结果

← [35 JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁](35-jmm-aqs.md) · [内容目录](../CONTENTS.md) · [05 suspend：回调先到和后到为何都能继续](05-continuation.md) →

> **本课目标**：分清接收者、调用次数和 JVM 的安全发布。在仓库根目录运行 `python3 tools/study.py show 04` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

`apply { build() }` 得到的还是 Builder，`by lazy` 里的请求失败后却又执行了。两件事都得先问：lambda 何时执行、谁拿走返回值？

> **源码范围**：Kotlin/JVM stdlib 2.1.10。

## 先走调用链

```text
调用点：receiver.apply → 以 receiver 为 this 执行 block → 返回 receiver
调用点：receiver.let → block(receiver) → 返回 block 结果
首次读委托属性：getValue → Lazy.value → 检查哨兵 → 锁内复查 → 初始化并发布
```

```mermaid
sequenceDiagram
    participant A as 调用者
    participant B as 扩展函数
    participant C as 委托
    participant D as 初始化器
    A->>B: 传接收者与 lambda
    B-->>A: apply 返回原对象，let 返回计算值
    A->>C: 首次读 value
    C->>D: 锁内复查后计算
    D-->>C: 成功后缓存
    C-->>A: 后续读走快路
```

## 对着源码推演

**源码 · kotlin-stdlib:2.1.10**　`kt!commonMain/kotlin/util/Standard.kt:79-85`

```kotlin
// 导读：T.() 是带接收者的函数类型。block 的最后一个值不会替换 this。
public inline fun <T> T.apply(block: T.() -> Unit): T {
    contract {
        callsInPlace(block, InvocationKind.EXACTLY_ONCE)
    }
    block()
    return this
}
```

**源码 · kotlin-stdlib:2.1.10**　`kt!commonMain/kotlin/util/Standard.kt:108-113`

```kotlin
// 导读：这里的 R 可以与 T 完全不同。两处 EXACTLY_ONCE 都描述进入函数后的调用次数。
public inline fun <T, R> T.let(block: (T) -> R): R {
    contract {
        callsInPlace(block, InvocationKind.EXACTLY_ONCE)
    }
    return block(this)
}
```

教学示例：`StringBuilder().apply { append("ab"); length }` 得到原 builder，换成 `.let { it.append("ab"); it.length }` 得到 `Int` 2。`x?.let` 的 x 为 null 时整个调用被跳过；`x.let` 可以把 null 当实参传进去。扩展函数的选择看声明类型，不是新增虚方法；接收者原有的虚方法仍可动态分派。Java 调用者读懂这段的关键是把接收者想成一个参数，而不是新建了匿名子类。

`inline` 允许编译器在调用处展开函数体，可能消掉函数对象开销，不代表后台运行。允许的内联 lambda 里裸 `return` 可能退出外层函数，`return@let` 只退出该 lambda。`noinline` 保留可传递的函数值，`crossinline` 禁止这种非局部返回。

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/util/LazyJVM.kt:72-87`

```kotlin
// 导读：默认同步实现：第一次检查走快速路径，等到锁的第二个线程还得再看一次。
val _v1 = _value
if (_v1 !== UNINITIALIZED_VALUE) {
    @Suppress("UNCHECKED_CAST")
    return _v1 as T
}

return synchronized(lock) {
    val _v2 = _value
    if (_v2 !== UNINITIALIZED_VALUE) {
        @Suppress("UNCHECKED_CAST") (_v2 as T)
    } else {
        val typedValue = initializer!!()
        _value = typedValue
        initializer = null
        typedValue
    }
```

若 A、B 都读到未初始化，A 先拿锁写入，B 此时不能再算一次。`_value` 的 volatile 可见性配合锁内复查实现发布；独立哨兵使 null 也可缓存。初始化抛错时尚未写结果，下一次读可重试。`PUBLICATION` 允许并发计算多次而采用一个结果；`NONE` 不协调多线程。别在允许重复执行的初始化器里扣款。

### 同一个 lazy，有人算出两个值，为什么两个读者仍可能拿到同一个结果？

上文读的是 JVM 默认 `SYNCHRONIZED`，下面切换到同文件的 `SafePublicationLazyImpl`。先把“执行初始化函数”和“把值正式交给所有读者”在时间线上分开。

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/util/LazyJVM.kt:119-129`

```kotlin
// 导读：先在 CAS 外计算，再争抢从哨兵到结果的单次发布。失败者在末尾读取已经发布的值，而不是返回自己的计算结果。
val initializerValue = initializer
// if we see null in initializer here, it means that the value is already set by another thread
if (initializerValue != null) {
    val newValue = initializerValue()
    if (valueUpdater.compareAndSet(this, UNINITIALIZED_VALUE, newValue)) {
        initializer = null
        return newValue
    }
}
@Suppress("UNCHECKED_CAST")
return _value as T
```

假设两个线程都已取到非空 initializer。A 算出对象 X，B 算出 Y，B 的 CAS 抢先成功并清掉 initializer。A 即使算完也不能覆盖 Y，它返回共享的 Y。结果可见一次，计算却发生两次。清掉函数还有助于释放闭包捕获的对象；已被 A 取到局部变量里的函数不会因此倒退成未执行。

这与前面 `apply` 的 EXACTLY_ONCE 完全不矛盾：后者描述一次进入 apply 对 lambda 的调用，不承诺整个进程只进入一次。若初始化动作是注册监听或申请外部资源，丢弃 X 并不会自动撤销它的副作用。要么让初始化可重复且便宜，要么用合适的互斥与资源所有权协议；默认同步模式也不能保证异常后永不重试。

## 设计模式与取舍

属性委托把“怎么取值”交给 Lazy，类似 Proxy 的按需访问；apply/let 则是语言工具，不是 Builder 模式本身。延迟创建把成本转移到第一个读者。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分离对象配置与昂贵初始化。 |
| OCP | 替换委托而不改变属性使用方式。 |
| LSP | 换模式前核对是否依赖只执行一次的副作用。 |
| ISP | 读者只需属性结果，不必接触初始化函数。 |
| DIP | 昂贵资源通过提供者注入，测试可替换。 |
| LoD | 避免嵌套多个隐式 this 去操纵深层对象。 |

## 易混点与验证

- **lazy 与 lateinit**：前者在读取时按策略计算，后者依赖外部赋值，过早读取会报错。
- **同步与线程切换**：锁不会把磁盘操作从主线程移走。
- **验证**：实验中让第一次初始化抛错，第二次成功，第三次命中。查看计数而非仅凭返回内容判断是否缓存。

[闭卷练习 04](../exercises/04-kotlin-functions.md) · ← [35 JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁](35-jmm-aqs.md) · [内容目录](../CONTENTS.md) · [05 suspend：回调先到和后到为何都能继续](05-continuation.md) →
