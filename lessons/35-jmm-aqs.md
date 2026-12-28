# 35 · JMM、ReentrantLock 与 AQS：唤醒为什么不等于拿锁

← [03 ThreadPoolExecutor：排队、拒绝与消失的异常](03-executor.md) · [内容目录](../CONTENTS.md) · [04 apply、let 与 lazy：谁返回谁，谁保存结果](04-kotlin-functions.md) →

> **本课目标**：从发布关系推导排队、重入、取消与公平性。在仓库根目录运行 `python3 tools/study.py show 35` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

线程 B 已经被 unpark，为什么又睡回去？锁是资源，队列是候场区，唤醒只给重新竞争的资格。先从 JMM 确定哪一次发布让前一线程的修改可见。

> **源码范围**：Android SDK 35 rev 1。这一版的节点状态与入队顺序不能由 JDK 8 的旧版 AQS 图代替。

## 先走调用链

```text
非公平 ReentrantLock.lock → initialTryLock → 失败后 AQS.acquire → 入队 → 设置 WAITING 后复检 → park
unlock → release → tryRelease → 持有计数归零才 signalNext → 被唤醒者重新 tryAcquire
```

```mermaid
sequenceDiagram
    participant A as 线程甲
    participant B as 锁
    participant C as 线程乙
    participant D as AQS
    A->>B: CAS 从 0 到 1
    A->>B: 同线程重入到 2
    C->>D: 排队并准备等待
    A->>B: 释放到 1 不交接
    A->>D: 释放到 0 唤醒后继
    D-->>C: 可重新尝试
    C->>B: 再次竞争
```

## 对着源码推演

`volatile` 的写与同一变量后续相应读、对同一把锁的释放与后续成功获取，建立可用于推理的 happens-before。它不是“每行都按墙钟时间写进内存”。例如先写普通字段 rows，再写 volatile ready=true，读者观察到这次 true 后才读 rows；如果先读 rows 再查 ready，就失去了这个推导顺序。`volatile int n` 的 `n++` 仍由读、算、写组成。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/locks/ReentrantLock.java:223-233`

```java
// 导读：非公平入口先尝试抢占；若持有者是自己则增加重入计数，避免自己等自己。
final boolean initialTryLock() {
    Thread current = Thread.currentThread();
    if (compareAndSetState(0, 1)) { // first attempt is unguarded
        setExclusiveOwnerThread(current);
        return true;
    } else if (getExclusiveOwnerThread() == current) {
        int c = getState() + 1;
        if (c < 0) // overflow
            throw new Error("Maximum lock count exceeded");
        setState(c);
        return true;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/locks/AbstractQueuedSynchronizer.java:709-717`

```java
// 导读：先把节点标成可被通知，下一轮重查后才 park。阻塞不是在第一次 CAS 失败的下一行立即发生。
} else if (node.status == 0) {
    node.status = WAITING;          // enable signal and recheck
} else {
    long nanos;
    spins = postSpins = (byte)((postSpins << 1) | 1);
    if (!timed)
        LockSupport.park(this);
    else if ((nanos = time - System.nanoTime()) > 0L)
        LockSupport.parkNanos(this, nanos);
```

如果释放发生在 WAITING 写之前，重查有机会直接获得；发生在标记后、park 前，unpark 的许可可让后续 park 直接返回。许可不会无限累加。被唤醒、超时、取消或伪唤醒都不是已经持有资源的证据。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/locks/ReentrantLock.java:172-180`

```java
// 导读：检查当前所有者，只有最后一层释放才清 owner。必须在 finally 成对 unlock。
protected final boolean tryRelease(int releases) {
    int c = getState() - releases;
    if (getExclusiveOwnerThread() != Thread.currentThread())
        throw new IllegalMonitorStateException();
    boolean free = (c == 0);
    if (free)
        setExclusiveOwnerThread(null);
    setState(c);
    return free;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/locks/AbstractQueuedSynchronizer.java:1007-1009`

```java
// 导读：只有 tryRelease 按同步器协议确认可交接才发信号。
if (tryRelease(arg)) {
    signalNext(head);
    return true;
```

如果甲刚释放，新来的丙可能先抢到非公平锁，乙恢复后只能重试。公平策略也不承诺线程调度绝对公平，尤其无参 tryLock 的语义要单看。Kotlin `withLock` 可替你做 finally，但 Java ReentrantLock 绑定线程，不适合在持有时跨可能换线程的挂起点；协程共享状态还可选择 Mutex 或单线程归约。

### 从 CAS 入队到 park：为什么要先写 prev，最后才补 next？

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/locks/AbstractQueuedSynchronizer.java:696-705`

```java
// 导读：先让新节点指向观察到的旧尾，以 casTail 决定谁成功排入。失败者会撤销本次 prev 并重试，只有胜者负责接上前驱的 next。
} else if (pred == null) {          // try to enqueue
    node.waiter = current;
    Node t = tail;
    node.setPrevRelaxed(t);         // avoid unnecessary fence
    if (t == null)
        tryInitializeHead();
    else if (!casTail(t, node))
        node.setPrevRelaxed(null);  // back out
    else
        t.next = node;
```

假设初始 head=tail=H，乙和丙同时读到 H。乙把 tail 从 H 改成 B，尚未写 H.next；丙拿 H 竞争就会失败，必须以新尾重试。这个瞬间从 tail 沿 prev 已能回到 H，反向却未必能走过来。不能拿某一瞬的 `head.next == null` 直接证明无人等待。

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/locks/AbstractQueuedSynchronizer.java:607-613`

```java
// 导读：signalNext 清除等待标记并发放许可。它没有把 state 写成“乙已获得锁”，也没把 owner 改成乙。
private static void signalNext(Node h) {
    Node s;
    if (h != null && (s = h.next) != null && s.status != 0) {
        s.getAndUnsetStatus(WAITING);
        LockSupport.unpark(s.waiter);
    }
}
```

如果释放刚好发生在乙接上 next 之前，乙尚未完成“标 WAITING、再次验证、再 park”这套动作；它会重新检查获取条件。若丙抢先占有，乙需要等丙之后释放。这个顺序与第 41 课的防丢唤醒有共同原则：**提交等待计划前，要能发现观察窗口中的状态变化。** 但 AQS 节点、LockSupport 许可和 Android eventfd 不是同一种对象。

## 设计模式与取舍

AQS 用 Template Method 分开排队机制与获取规则。公平性可能改善等待分布，也可能因交接增加成本，评估吞吐和 p99 两项。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | AQS 管等待，子类定义 state 的含义。 |
| OCP | 读写锁与独占锁可共享等待基础设施。 |
| LSP | 替代实现必须遵循释放成功的布尔契约。 |
| ISP | 可取消等待与不可中断入口不要混用。 |
| DIP | 领域代码依赖原子更新边界，不直接操作节点。 |
| LoD | 不要把队长暴露给调用方决定能否写。 |

## 易混点与验证

- **互斥与可见**：只做可见性发布不能保护跨多字段的不变量。
- **阻塞与挂起**：park 占用一条等待线程；协程可在挂起后归还执行线程。
- **验证**：在两个线程中让 A 连续 lock 两次，B 用闸门分阶段 tryLock。A 释放一次仍应拿不到；释放两次且无第三者时才能成功。用持锁时间和排队时间分别诊断。

[闭卷练习 35](../exercises/35-jmm-aqs.md) · ← [03 ThreadPoolExecutor：排队、拒绝与消失的异常](03-executor.md) · [内容目录](../CONTENTS.md) · [04 apply、let 与 lazy：谁返回谁，谁保存结果](04-kotlin-functions.md) →
