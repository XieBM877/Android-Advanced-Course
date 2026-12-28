# 02 · ThreadLocal：同一个 key，为什么读到别人的请求

← [34 ConcurrentHashMap 扩容与计算：迁移时读者去哪找](34-chm-transfer.md) · [内容目录](../CONTENTS.md) · [03 ThreadPoolExecutor：排队、拒绝与消失的异常](03-executor.md) →

> **本课目标**：画出 Thread 到 value 的强弱引用图，解释线程复用。在仓库根目录运行 `python3 tools/study.py show 02` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

请求 B 没设用户，日志却带着 A 的 ID。`ThreadLocal` 不是“每次任务一个盒子”，是每条线程自带一张表；任务和线程的寿命不一样。先复习第 01 课的 key 与 value，但这张表并不是 HashMap。

## 先走调用链

```text
任务 A 所在线程 T：local.set → getMap(T) → T.threadLocals 存入 (local, A)
同一 T 执行 B：local.get → map.getEntry(this) → 命中旧值，未命中才初始化
Android：Looper.prepare → sThreadLocal.set；Looper.myLooper → sThreadLocal.get
```

```mermaid
sequenceDiagram
    participant A as 任务甲
    participant B as 线程T
    participant C as 局部表
    participant D as 任务乙
    A->>B: 设置请求 A
    B->>C: 按 local 身份写入 A
    D->>B: 复用相同 worker
    B->>C: 用相同 local 查询
    C-->>D: 漏清理时仍得到 A
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/lang/ThreadLocal.java:161-172`

```java
// 导读：先选当前线程的表，再以当前 ThreadLocal 对象为 key。找到值为 null 的 Entry 也算命中。
public T get() {
    Thread t = Thread.currentThread();
    ThreadLocalMap map = getMap(t);
    if (map != null) {
        ThreadLocalMap.Entry e = map.getEntry(this);
        if (e != null) {
            @SuppressWarnings("unchecked")
            T result = (T)e.value;
            return result;
        }
    }
    return setInitialValue();
```

`this` 是那把钥匙，不是执行任务的对象。一个全局静态的 `ThreadLocal` 可以在两条线程上对应两个值；同一条线程也能用两个不同的 `ThreadLocal`。没有表或没有条目才进入 `setInitialValue()`。`set(null)` 与 `remove()` 的不同在这里已经显现。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/lang/ThreadLocal.java:253-255`

```java
// 导读：表的拥有者是 Thread，不是静态字段所在的类。
ThreadLocalMap getMap(Thread t) {
    return t.threadLocals;
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/lang/ThreadLocal.java:329-336`

```java
// 导读：弱的是 referent 即 key；value 仍是普通强引用。
static class Entry extends WeakReference<ThreadLocal<?>> {
    /** The value associated with this ThreadLocal. */
    Object value;

    Entry(ThreadLocal<?> k, Object v) {
        super(k);
        value = v;
    }
```

画一条从长寿命 worker 出发的路径：`Thread → threadLocals → table[i] → value → Activity`。即使某次 GC 清掉弱 key，value 仍可沿这条路径到达。探测、插入等路径会做部分清理，不能把 GC 当作及时清理协议。若 key 本身是 static 强可达，甚至不必等到弱引用失效就会串数据。

教学示例（Java，独占且不嵌套的任务边界）：

```java
requestId.set(id);
try {
    handle();              // 抛异常也不能把身份留在 worker 上
} finally {
    requestId.remove();    // 必须由绑定它的这条线程执行
}
```

若允许嵌套，应保存并恢复外层绑定，且定义“无绑定”和“绑定 null”的区别。Kotlin 协程挂起后可能换线程，原始 ThreadLocal 不会自动跟着逻辑请求走；显式传参，或在适用时用 `asContextElement` 安装给定值，不要假定块内 set 会自动回写上下文。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Looper.java:115-120`

```java
// 导读：同一线程第二次 prepare 会在新建之前失败；这不是整个进程只能建一个 Looper。
private static void prepare(boolean quitAllowed) {
    if (sThreadLocal.get() != null) {
        throw new RuntimeException("Only one Looper may be created per thread");
    }
    sThreadLocal.set(new Looper(quitAllowed));
}
```

## 设计模式与取舍

`ThreadLocal` 是线程限定存储机制；`initialValue()` 是可覆盖的初始化钩子，具有 Template Method 的局部特征。隐式上下文减少传参，也隐藏了依赖和清理成本。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 绑定与清理放同一个边界，业务处理不负责线程复用。 |
| OCP | 可通过初始值提供者增加默认策略。 |
| LSP | 替换上下文实现后仍须保留隔离与恢复语义。 |
| ISP | 读取日志 ID 的接口不应能改写用户身份。 |
| DIP | 业务依赖请求上下文而非具体线程池。 |
| LoD | 不要跨层读取 Thread 内部字段，显式传必要的 ID。 |

## 易混点与验证

- **隔离引用不等于隔离对象**：两个线程如果 set 同一可变列表，仍可能 race。
- **线程结束不等于任务结束**：固定池 worker 可能执行几千个任务；Looper 也不由每条消息单独创建。
- **验证**：用单 worker 顺序提交 A、B，先 `get()` 等待 A，再执行 B。比较 `finally` 有无 remove，记录线程名。换成双 worker 后，若两次不是同一线程，不能用该次结果证明已修复。

[闭卷练习 02](../exercises/02-thread-local.md) · ← [34 ConcurrentHashMap 扩容与计算：迁移时读者去哪找](34-chm-transfer.md) · [内容目录](../CONTENTS.md) · [03 ThreadPoolExecutor：排队、拒绝与消失的异常](03-executor.md) →
