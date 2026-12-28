# 40 · Android 17 DeliQueue：从共享链表到 CAS 栈和双堆

← [39 nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒](39-native-poll.md) · [内容目录](../CONTENTS.md) · [41 DeliQueue 的睡眠握手：如何避免丢唤醒](41-wake-race.md) →

> **本课目标**：解释优先级反转、发布顺序、屏障和删除协议。在仓库根目录运行 `python3 tools/study.py show 40` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

为什么 Android 要换一个用了很多年的队列？想象后台线程正在长链里找插入点，刚拿住监视器就被系统抢占。主线程即使已经有到期的输入或帧任务，也可能卡在同一把锁上。**优先级反转的代价是主线程被另一个线程的调度时机绑架，而不是链表本身慢这么简单。**

> **源码范围**：Android 17 QPR2 · frameworks/base、Android 17 QPR2 · build/release、Android SDK 35 rev 1。Android 17 只跟 CombinedDeliMessageQueue，SDK 35 是旧实现对照。

## 先走调用链

```text
构建与启动：选择 MessageQueue.java → PlatformCompat → ProcessList → ActivityThread → setUseDeliQueue
多写者：enqueueMessageUnchecked → 分配 insertSeq → MessageStack.pushMessage → CAS 发布 → 更新等待状态
单读者：nextMessage → heapSweep → drainFreelist → peek 两个堆 → 比较屏障与时间 → markRemoved → remove
```

```mermaid
sequenceDiagram
    participant A as 写者甲
    participant B as 共享栈
    participant C as 写者乙
    participant D as Looper
    participant E as 同步堆
    participant F as 异步堆
    participant G as Handler
    A->>B: 序号 1，截止 120，CAS 发布
    C->>B: 序号 2，截止 105，CAS 发布
    D->>B: acquire 扫到上次水位
    D->>E: 归入普通消息和屏障
    D->>F: 归入异步消息
    D->>D: 比较两堆最早候选与屏障
    D->>G: 标记成功后交付
```

## 对着源码推演

### 1. 先证明你读的是哪个实现

本章核对日为 **2026-12-28**。从当时可核实的 Android 17 公开平台发行分支 `android17-qpr2-release` 选取 `frameworks/base` 提交 `008444ab4b0b846a884dcbe6de97d8d5cd4e7451` 的 **CombinedDeliMessageQueue** 路径，并非断言所有 ROM 都编入了它。第 09 课仍是 SDK 35 的旧算法；其他版本中看到 `ConcurrentMessageQueue`、另一套节点或数据结构不能直接代入本课。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/Android.bp:318-327`

```text
// 导读：构建阶段按 release 配置生成 MessageQueue.java。注意条件默认值和本课选择的具体目录并非同一个名字。
// Output the selected android/os/MessageQueue.java implementation
release_package_messagequeue_implementation_srcs {
    name: "messagequeue-gen",
    soong_config_variables: {
        release_package_messagequeue_implementation: {
            srcs: ["android/os/%s"],
            conditions_default: {
                srcs: ["android/os/CombinedMessageQueue/*.java"],
            },
        },
```

**源码 · android17-qpr2-release @ 1dd4bb079b8d**　`release!flag_values/cp1a/RELEASE_PACKAGE_MESSAGEQUEUE_IMPLEMENTATION.textproto:1-4`

```text
// 导读：同一公开发布仓库的 cp1a 配置明确选择 CombinedDeliMessageQueue。这是构建选择的实例，不是所有产品的最终配置。
name: "RELEASE_PACKAGE_MESSAGEQUEUE_IMPLEMENTATION"
value {
  string_value: "CombinedDeliMessageQueue/*.java"
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:78-80`

```java
// 导读：兼容变更 421623328，EnabledAfter BAKLAVA 即默认 targetSdk 超过 36 的门槛，不能只看设备 API。
@ChangeId
@EnabledAfter(targetSdkVersion = android.os.Build.VERSION_CODES.BAKLAVA)
public static final long USE_NEW_MESSAGEQUEUE = 421623328L;
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/compat/PlatformCompat.java:470-472`

```java
// 导读：系统侧按应用信息询问兼容设置；ProcessList.java:2627 取得该决定后把它带进进程启动参数。
public boolean getUseDeliQueue(ApplicationInfo appInfo) {
    return mCompatConfig.isChangeEnabled(USE_NEW_MESSAGEQUEUE, appInfo);
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/app/ActivityThread.java:9857-9862`

```java
// 导读：在 prepareMainLooper 之前读取参数。这里是进程选择，不是每条 Handler 临时挑一套算法。
} else if (args[i].startsWith("--use-deliqueue=")) {
    boolean useDeliQueue =
            Boolean.parseBoolean(args[i].substring(args[i].indexOf('=') + 1));
    // This must be called before Looper.prepareMainLooper(), which will
    // instantiate a MessageQueue.
    MessageQueue.setUseDeliQueue(useDeliQueue);
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:169-178`

```java
// 导读：还要看全量开关与首次初始化；下一步 computeUseDeliQueue 在 181–197 行继续考虑兼容和进程情况。
public static void setUseDeliQueue(boolean enable) {
    if (!sUseDeliQueueInitialized) {
        if (!enable && !android.os.Flags.enableDeliqueueForAllApps()) {
            sUseDeliQueue = false;
        } else {
            final boolean useDeliQueue = computeUseDeliQueue(enable);
            sUseDeliQueue = useDeliQueue;
        }
    }
    sUseDeliQueueInitialized = true;
```

因此，“系统版本到了”“targetSdk 到了”“看见字段存在”都不是独立的运行证明。尤其不能依赖反射遍历 `mMessages` 判空。测试优先用公开的同步机制和 TestLooperManager，实机对照须记录 build、target、兼容配置、是否自定义系统。

### 2. 老方案的瓶颈在哪里？

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/MessageQueue.java:594-597`

```java
// 导读：这是 SDK 35 的入队临界区。next 在同一对象上同步，按时间插入中段可能需要遍历。
synchronized (this) {
    if (msg.isInUse()) {
        throw new IllegalStateException(msg + " This message is already in use.");
    }
```

旧实现不是每次都 O(n)：头插、已知尾部等情况有快路。真正危险的是**锁内长尾 × 写者被抢占**。即使主线程只想拿队头也不得不等。改成并发优先队列若仍需要一把公共堆锁，不能消除这个根因；直接用 FIFO 又无法表达延迟任务和屏障。新设计让生产者只发布，排序归一个消费者。

### 3. 入口用栈，为什么没有倒序执行？

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:397-406`

```java
// 导读：普通消息与 when=0 的队首消息分别递增、递减序号，先填元数据，再尝试发布。

private boolean enqueueMessageUnchecked(@NonNull Message msg, long when) {
    long seq = when != 0 ? ((long) sNextInsertSeq.getAndAdd(this, 1L) + 1L)
            : ((long) sNextFrontInsertSeq.getAndAdd(this, -1L) - 1L);
    msg.when = when;
    msg.insertSeq = seq;
    msg.markInUse();
    incAndTraceMessageCount(msg, when);

    if (!mStack.pushMessage(msg)) {
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageStack.java:74-84`

```java
// 导读：典型 Treiber 风格。CAS 失败必须重新读 top 并重接 next；release 发布此前写入，退出哨兵可拒绝后续写入。
public boolean pushMessage(Message m) {
    Message current;
    do {
        current = mTopValue;
        if (isQuittingMessage(current)) {
            return false;
        }
        m.next = current;
    } while (!sTop.weakCompareAndSetRelease(this, current, m));
    return true;
}
```

甲乙都读到 top=P。甲先成功，乙若还以 P 为 expected 就会失败；重试将自己的 next 改为甲，才不会把甲挤掉。weak CAS 还可能伪失败。成功时只改变共享入口，不意味着 Java 调度已经结束，后面还有第 41 课的唤醒协议。不同写者的**序号分配、CAS 成功、调用返回**是三个时点，不要拿日志返回顺序当全局顺序。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageStack.java:227-240`

```java
// 导读：acquire 先取本轮扫描起点，旧的 mLooperProcessed 是停止水位。不是每次把整条栈倒空。
public void heapSweep() {
    Message current = (Message) sTop.getAcquire(this);

    if (current != null && isQuittingMessage(current)) {
        if (current.next != null) {
            current.next.prev = current;
        }
        current = current.next;
    }

    Message prevLooperProcessed = mLooperProcessed;
    mLooperProcessed = current;

    while (current != null && current != prevLooperProcessed) {
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageStack.java:246-250`

```java
// 导读：只把未逻辑删除的新消息交给对应堆。栈被其他操作保留作扫描索引。
    if (!current.isRemoved()) {
        getHeap(current).add(current);
    }
    current = current.next;
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageHeap.java:181-191`

```java
// 导读：标记堆内下标并上浮。知道 heapIndex 后删除可修补局部，不必按时间再搜整个堆。
public void add(@NonNull Message m) {
    maybeGrow();

    int i = mNumElements++;
    m.heapIndex = i;
    mHeap[i] = m;

    // We sift up to ensure that the heap invariant is maintained,
    // but we don't care whether the message was actually moved.
    boolean unused = siftUp(i);
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/Message.java:653-664`

```java
// 导读：先比 when，相同时比较 insertSeq。堆的排序键与栈的物理先后完全是两件事。
/*package*/ static int compareMessages(@NonNull Message m1, @NonNull Message m2) {
    // Implement the comparison with branchless logic.
    final long when1 = m1.when;
    final long when2 = m2.when;
    final long insertSeq1 = m1.insertSeq;
    final long insertSeq2 = m2.insertSeq;
    final int whenSign = Long.signum(when1 - when2);
    final int insertSeqSign = Long.signum(insertSeq1 - insertSeq2);
    // whenSign takes precedence over insertSeqSign, so the formula below is such that
    // insertSeqSign
    // only matters as a tie-breaker if whenSign is 0.
    return whenSign * 2 + insertSeqSign;
```

假设本轮扫到普通 A(120,1)、B(105,2)、C(105,3)，栈头可能是 C，堆会选 B、C、A。两个 `when=0` 的队首操作用越来越小的序号，后插的可先取。这个推演假定三者都已被本轮纳入比较，没有要求系统等待一个尚未发布的更小序号。

### 4. 为什么不是一个堆？取消靠什么？

```mermaid
flowchart TD
    P1[写线程甲] -->|CAS| S[共享消息栈]
    P2[写线程乙] -->|CAS| S
    S -->|Looper 扫描新增部分| H{类型}
    H -->|普通或屏障| A[同步最小堆]
    H -->|异步| B[异步最小堆]
    A --> Q{同步堆顶是屏障吗}
    B --> Q
    Q -->|是| X[只考虑最早异步候选]
    Q -->|否| Y[比较两个非空堆顶]
    X --> Z{存在且到点吗}
    Y --> Z
    Z -->|是| M[争取 REMOVED 标记后交付]
    Z -->|否| W[发布等待状态或重扫]
```

图中只画正常 `next`，不含 peek、退出、测试辅助接口。**栈解决并发发布，堆解决最早候选，等待状态解决会不会错过新任务。** 这三件事分别回答“如何写入”“取哪条”“睡多久”。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:640-647`

```java
// 导读：同步堆头是屏障时，直接看异步堆头；若还没到期，下一次等待按异步候选算。
if (isBarrier(msg)) {
    if (asyncMsg != null && (returnEarliest || now >= asyncMsg.when)) {
        found = asyncMsg;
    } else {
        syncBarrier = msg;
        next = asyncMsg;
    }
} else { /* No barrier. */
```

同步堆包含普通消息和屏障，异步堆单列。没有屏障时比较两个堆顶，不是“异步永远优先”。一个混合最小堆只保证根最小，不保证被屏障挡住后能快速找到最早异步项。分堆换取两个 O(1) 的堆顶判断。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/Message.java:158-166`

```java
// 导读：取消和取走都争同一个 REMOVED 位。胜者唯一，其他参与者发现已标记便放弃。
public boolean markRemoved() {
    int localFlags;
    do {
        localFlags = this.flags;
        if ((localFlags & FLAG_REMOVED) != 0) {
            return false;
        }
    } while (!sFlags.compareAndSet(this, localFlags, localFlags | FLAG_REMOVED));
    return true;
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageStack.java:144-154`

```java
// 导读：外部匹配删除先标记、清引用，借 nextFree 串到待清理列表，不让多个写者同时去修堆。
while (current != null) {
    if (messageMatches(current, compare, h, what, object, r, when)
            && current.markRemoved()) {
        if (firstRemoved == null) {
            firstRemoved = current;
        }
        current.clearReferenceFields();
        // nextFree links each to-be-removed message to the one processed before.
        current.nextFree = prev;
        prev = current;
        numRemoved++;
```

Looper 之后 drainFreelist 做物理清理；如果它已经赢得交付，remove 不会中断已运行的 Runnable。匹配 `removeCallbacks` 仍可能线性扫描。别用“无锁”把扫描、堆维护和生命周期清理都抹掉。

| 操作 | SDK 35 对照路径 | 选中的 DeliQueue 路径 |
|---|---|---|
| 跨线程入队 | 共用监视器，中段可线性搜索 | 栈顶一次成功更新是常数工作，竞争会重试 |
| 有序化 | 插入时维持链序 | 消费者批量扫 k 个新项，逐项入堆通常 O(k log n)，扩容另计 |
| 选择与删除 | 普通取头快，屏障后可能扫描 | 看双堆顶，堆内删除通常 O(log n) |
| 代价 | 锁竞争和优先级反转 | CAS 热点、额外索引、内存、清理与 Looper 批处理尾延迟 |

没有任何一步能让主线程并行执行两个 UI 回调。生产者更快也可能加速积压，所以还应在上游合并重复刷新。第 41 课检查去掉监视器后最容易被漏掉的睡眠竞态。

### 已经把消息标成 REMOVED，为什么还需要 freelist？

先做一个错误改造：让任何调用 removeCallbacks 的线程读到 `heapIndex` 后立刻在堆数组上 swap 并下沉。恰好 Looper 正在 siftUp，刚刚读出的下标可能已经属于另一条消息。若再用一把全局锁保护两边，就重新引入了本章想缩短的跨线程等待。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageStack.java:258-273`

```java
// 导读：Looper 原子取走本批待清理链，保留 nextFree 再逐条摘除。清理时继续发生的删除可以进入下一批。
public void drainFreelist() {
    boolean shrinkSyncHeap = false;
    boolean shrinkAsyncHeap = false;
    Message current = (Message) sFreelistHead.getAndSetAcquire(this, null);
    while (current != null) {
        Message nextFree = current.nextFree;
        current.nextFree = null;
        if (maybeRemoveFromHeap(current)) {
            if (current.isAsynchronous()) {
                shrinkAsyncHeap = true;
            } else {
                shrinkSyncHeap = true;
            }
        }
        removeFromStack(current);
        current = nextFree;
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/MessageStack.java:307-311`

```java
// 导读：只有已经拥有堆下标的消息才需要从堆卸下。尚未归堆就被逻辑删除的消息没有必要再做堆删除。
if (m.heapIndex >= 0) {
    getHeap(m).removeMessage(m);
    return true;
}
return false;
```

| 取消落点 | 哪层已经可见 | 后续责任 |
|---|---|---|
| push 之后、sweep 之前 | 在栈，尚无有效堆下标 | sweep 略过已移除项，清理链处理物理链接 |
| 已入堆、交付前 | 堆中还有对应位置 | 逻辑标记阻止再次赢得交付，Looper 负责堆结构维护 |
| 分发方先赢得标记 | 消费权已交出 | 不能把 remove 当作中断，业务仍要防迟到结果 |

`next` 表示原栈顺序，`nextFree` 串起的是另一批待清理成员。只需要一位来争取逻辑归属，却需要额外索引和队列来回收结构。无锁的收益是改变谁会等谁，不是让每次删除都变成常数成本。

## 设计模式与取舍

多生产者、单消费者的职责划分，加上 Treiber 风格栈和按时序比较的堆。lock-free 描述特定并发进度与共享发布热路径，不等于 wait-free、全进程无锁或线程永不睡眠。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 发布、排序、唤醒与物理清理分别负责。 |
| OCP | 可替换内部表示而不改 Handler 调用方式。 |
| LSP | 必须保留屏障、时间、取消和退出语义。 |
| ISP | 业务通过 Handler 投递，不依赖内部节点。 |
| DIP | 测试依赖可观察消息结果和时间，不依赖私有字段。 |
| LoD | 不要沿 mMessages 反射推断空闲或卡死。 |

## 易混点与验证

- **CAS 与公平**：系统能前进不等于特定写者有固定重试上限。低竞争下额外结构也可能比原链表更贵。
- **快入队与快显示**：批量归堆把成本移到消费端；用入队 p99、到期后延迟 p99、丢帧率、CPU 和分配量共同验收。
- **验证**：先跑 [双堆语义模型](../labs/README.md)，再在可控系统构建上用同样写者数、延迟分布、取消比例和回调成本做 A/B。若主因是回调本身重，换队列不一定改善帧率。

[闭卷练习 40](../exercises/40-deliqueue.md) · ← [39 nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒](39-native-poll.md) · [内容目录](../CONTENTS.md) · [41 DeliQueue 的睡眠握手：如何避免丢唤醒](41-wake-race.md) →
