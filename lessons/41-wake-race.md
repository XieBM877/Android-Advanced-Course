# 41 · DeliQueue 的睡眠握手：如何避免丢唤醒

← [40 Android 17 DeliQueue：从共享链表到 CAS 栈和双堆](40-deliqueue.md) · [内容目录](../CONTENTS.md) · [10 Binder：看似普通的方法调用在哪里换了进程](10-binder.md) →

> **本课目标**：枚举扫描与入队的交错，建立 ANR 证据链。在仓库根目录运行 `python3 tools/study.py show 41` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

假设去掉原来的公共锁：主线程刚扫完队列，准备睡到 300；写者此时放入 120 的任务，却看主线程还醒着，于是不写 eventfd。若双方各自只读一次布尔值，120 的任务就会晚到。DeliQueue 用等待状态的原子握手解决这个问题。

> **源码范围**：Android 17 QPR2 · frameworks/base。

## 先走调用链

```text
Looper：nextMessage → 读 counter 快照 → heapSweep → 算候选与截止 → CAS 发布等待计划
写者：先 push → 读 mWaitState → 推进 counter 或更新 deadline 状态 → CAS 成功才决定 concurrentWake
CAS 冲突 → 按角色重新选候选或重读等待状态；到期任务还需 markRemoved 胜出
```

```mermaid
sequenceDiagram
    participant A as Looper
    participant B as 等待状态
    participant C as 堆
    participant D as 写者
    participant E as 栈
    A->>B: 读取活动计数 C
    A->>C: 扫新消息并计划睡到 300
    D->>E: 先发布 120 的消息
    D->>B: 将 C 改为 C 加一
    A->>B: 旧 C 提交 deadline 失败
    A->>C: 重扫发现 120
    A->>B: 提交新的截止计划
```

## 对着源码推演

### 1. 不把“睡着了”当唯一状态

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/WaitState.java:28-34`

```java
// 导读：bit 63 区分活动计数和等待状态；在等待编码中 bit 62 表示是否存在同步屏障。
private static final long IS_COUNTER = 1L  << 63;
private static final long HAS_SYNC_BARRIER = 1L << 62;
private static final long MASK = ~(IS_COUNTER | HAS_SYNC_BARRIER);

public static boolean isCounter(long state) {
    return (state & IS_COUNTER) != 0;
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/WaitState.java:53-62`

```java
// 导读：等待状态中，去掉标志再右移 20 位才是毫秒时间戳。incrementDeadline 的加一不是每次都把唤醒推迟一毫秒。
private static final long COUNTER_BITS = 20;
public static long getTSMillis(long state) {
    return (state & MASK) >>> COUNTER_BITS;
}

public static long incrementDeadline(long state) {
    long bits = state & ~MASK;
    long ts = state & MASK;
    return (ts + 1) | bits;
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/WaitState.java:64-70`

```java
// 导读：按毫秒左移 20 位构造计划，再按需加上屏障标记，留出低位变化空间。
public static long composeDeadline(long deadlineMS, boolean syncBarrier) {
    long state = deadlineMS << COUNTER_BITS;
    if (syncBarrier) {
        state |= HAS_SYNC_BARRIER;
    }

    return state;
```

手算一次：不带屏障的 deadline 300 编成 `300L << 20`，普通迟到写者把低位变为 1，解码仍是 300，但比较整字的 CAS 能察觉状态变化。低位不是消息数量，也不是无限长的版本号；不要把未进位时的性质外推为任意次更新后的数学保证。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:576-587`

```java
// 导读：选择之前回到活动计数形态，记录 oldWaitState。先拍照再扫描，才能发现扫描期间发生的新工作。
long oldWaitState = mWaitState;
final long zeroCounter = WaitState.initCounter();
while (!WaitState.isCounter(oldWaitState)) {
    if (sWaitState.compareAndSet(this, oldWaitState, zeroCounter)) {
        oldWaitState = zeroCounter;
        break;
    }
    oldWaitState = mWaitState;
}

mStack.heapSweep();
mStack.drainFreelist();
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:716-722`

```java
// 导读：根据有资格的下一条消息计算等待差值，不是对所有消息取最小时间。
if (nextMessageWhen > now) {
    mNextPollTimeoutMillis = (int) Math.min(nextMessageWhen - now,
            Integer.MAX_VALUE);
    nextDeadline = now + mNextPollTimeoutMillis;
} else {
    mNextPollTimeoutMillis = 0;
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:732-746`

```java
// 导读：先发布屏障信息，再用旧状态尝试提交计划；失败就重新循环。交付和取消还要竞争标记。
mSyncBarrier = syncBarrier;
/*
 * Try to swap waitstate back from a counter to a deadline. If we can't then that means
 * the counter was incremented and we need to loop back to pick up any new items.
 */
if (!sWaitState.compareAndSet(this, oldWaitState,
        WaitState.composeDeadline(nextDeadline, syncBarrier != null))) {
    continue;
}
if (found != null || nextDeadline != 0) {
    if (found != null && !peek) {
        if (!found.markRemoved()) {
            continue;
        }
        mStack.remove(found);
```

等待变量有两种含义：活动阶段用变化的计数反映期间是否有人插入；等待阶段携带截止时间及屏障信息等。它不是队列长度。只比较 `isSleeping=false` 会把“扫前没睡”和“扫完准备睡”混为一谈。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:435-451`

```java
// 导读：活动时更改计数即可；不早于原截止时无需额外通知；更早且异步时可越过屏障，需要叫醒。
if (WaitState.isCounter(waitState)) {
    // Looper is already awake
    newWaitState = WaitState.incrementCounter(waitState);
    checkBarrier = null;
    needWake = false;
} else if (msg.when >= WaitState.getTSMillis(waitState)) {
    // The enqueued message is not earlier than the current wake
    // deadline, so we don't need to wake.
    newWaitState = WaitState.incrementDeadline(waitState);
    checkBarrier = null;
    needWake = false;
} else if (msg.isAsynchronous()) {
    // The enqueued message has an earlier deadline.
    // It is async, so it can bypass barriers.
    newWaitState = WaitState.initCounter();
    checkBarrier = null;
    needWake = true;
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:454-465`

```java
// 导读：普通消息还需比较屏障顺序。被拦住的早消息不必为了白看一眼而唤醒。
Message barrier = WaitState.hasSyncBarrier(waitState) ? mSyncBarrier : null;
boolean blockedByBarrier =
        barrier != null && Message.compareMessages(barrier, msg) < 0;
if (blockedByBarrier) {
    newWaitState = WaitState.incrementDeadline(waitState);
    checkBarrier = barrier;
    needWake = false;
} else {
    newWaitState = WaitState.initCounter();
    checkBarrier = null;
    needWake = true;
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:468-480`

```java
// 导读：CAS 后若先前依据的屏障对象已变，不能继续沿用不唤醒的判断。重试不是把同一条消息再压一次栈。
if (sWaitState.compareAndSet(this, waitState, newWaitState)) {
    if (checkBarrier != null && checkBarrier != mSyncBarrier) {
        /*
        * If barrier state changed underneath us and we chose not to wake the
        * looper thread, we have to recheck to ensure that the barrier we saw was
        * actually in place while we did the CAS.
        */
        continue;
    }
    if (needWake) {
        concurrentWake();
    }
    return true;
```

### 2. 写出两种先后关系，才能谈没有丢通知

| 情况 | 先成功的状态变更 | 另一方如何发现 | 结果 |
|---|---|---|---|
| 写者在扫描中抢先 | C → C+1 | Looper 用旧 C 提交失败 | 重扫新消息，无需 write |
| Looper 抢先 | C → 等待 300 | 更早可投递的写者看到等待，或 CAS 失败后重读 | 转活动并唤醒 |
| 写入 400 | 已计划 300 | 不需要提前 | 保持原截止，少一次唤醒 |
| 写入普通 120，屏障 110 | 120 暂不可投 | 复核屏障仍成立 | 等真正可投递的变化 |

这是针对单次入队与进入等待的关键交错推演，不是完整形式化证明。要再加一层，若 nativeWake 发生在 syscall 之前，第 39 课的 eventfd 计数能保留信号。Java 解决“要不要通知”，Linux 解决“已通知时还没开始等”。两者缺一不可。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:299-307`

```java
// 导读：唤醒前取 native 指针生命周期引用，finally 归还。否则最后一次 wake 可能和 dispose 竞跑。
private void concurrentWake() {
    if (incrementMptrRefs()) {
        try {
            nativeWake(mPtr);
        } finally {
            decrementMptrRefs();
        }
    }
}
```

### 3. 用 ANR 验收，而不是只背结构

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/am/AnrHelper.java:235-241`

```java
// 导读：报告处理时间与记录时间有差。这里的过期报告判断影响采集范围，不是输入 ANR 的触发阈值。
final long startTime = SystemClock.uptimeMillis();
// If there are many ANR at the same time, the latency may be larger.
// If the latency is too large, the stack trace might not be meaningful.
final long reportLatency = startTime - r.mTimestamp;
final boolean onlyDumpSelf = reportLatency > EXPIRED_REPORT_TIME_MS
        || startTime < SELF_ONLY_AFTER_BOOT_MS;
r.appNotResponding(onlyDumpSelf);
```

把一次输入拆成 T0 入队、T1 唤醒、T2 Running、T3 dispatch 开始、T4 回调结束、T5 帧呈现。若 T1→T2 大，查 CPU 调度；T2→T3 大，查前置工作、barrier 和 backlog；T3→T4 大，查业务、同步 IPC 与持锁；T4→T5 大，查 RenderThread、GPU、合成。日志抓在 T5 之后时线程早可能回到 poll。不同事件源不一定都有上述每个时间点，缺证据不要硬补。

### 什么都没 post，只移除一条屏障，也可能需要唤醒吗？

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:1361-1376`

```java
// 导读：这是 removeSyncBarrier 的 DeliQueue 分支。活动时推进计数；等待且计划带屏障时转成活动形态并设置唤醒意图。
if (WaitState.isCounter(waitState)) {
    // Thread is already awake and processing messages
    newWaitState = WaitState.incrementCounter(waitState);
    needWake = false;
} else if (!WaitState.hasSyncBarrier(waitState)) {
    // Thread is asleep but not waiting on sync barrier
    newWaitState = WaitState.incrementDeadline(waitState);
    needWake = false;
} else {
    // Thread is asleep, wake up
    newWaitState = WaitState.initCounter();
    needWake = true;
}
if (sWaitState.compareAndSet(this, waitState, newWaitState)) {
    break;
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:1378-1381`

```java
// 导读：成功提交状态变化后才按需要调用 concurrentWake。移除操作也能让以前不可执行的工作变成可执行。
if (needWake) {
    // Wake up next() in case it was sleeping on this barrier.
    concurrentWake();
}
```

设 t=100，队列中有已生效的屏障、普通 S(110) 和异步 A(300)。旧等待计划只考虑 A。若到 150 时在另一线程移除了有效屏障，S 已经迟了 40 ms。若只做链表或堆删除却不更新等待协议，原来等到 300 的计划仍可能有效，S 还要多等 150 ms。若由 Looper 自己在帧内移除，活动计数分支使它下次重判，不是靠中断当前回调来抢跑 S。

这里是针对具体状态分支的时序推演，应用不应操纵隐藏屏障。`queue_model.py` 的十种交错只覆盖入队与提交等待，并没有覆盖本段移除协议；不能把模型通过当成这一竞态的实测证明。

## 设计模式与取舍

这里是带状态版本的乐观提交和条件唤醒。多一次 CAS 换掉共同锁持有期间的依赖，也引入更复杂的退出、屏障和竞争协议。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 把休眠计划与业务消息拆开。 |
| OCP | 阈值和监控可独立于消息处理器演进。 |
| LSP | 优化必须不改变最早可投递任务的正确性。 |
| ISP | 外部调用者不应感知计数位布局。 |
| DIP | 用可控时钟和通知接口做交错实验。 |
| LoD | ANR 归因从证据链出发，不窥探单个内部值下结论。 |

## 易混点与验证

- **counter 与数量**：它用来识别观察窗口变化，不是统计未消费消息的 size。
- **通知与执行**：一次唤醒可以合并多个入队，已运行的任务不因此被抢占。
- **验证**：运行 [等待握手模型](../labs/README.md) 枚举写者先和读者先；再在可调试系统上观察实际 CAS 与 nativeWake。模型不模拟完整内存序、屏障移除或退出。

[闭卷练习 41](../exercises/41-wake-race.md) · ← [40 Android 17 DeliQueue：从共享链表到 CAS 栈和双堆](40-deliqueue.md) · [内容目录](../CONTENTS.md) · [10 Binder：看似普通的方法调用在哪里换了进程](10-binder.md) →
