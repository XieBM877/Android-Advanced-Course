# 09 · MessageQueue 与 Choreographer：到点为何还不跑

← [08 Handler：post 到底把什么交给了谁](08-handler.md) · [内容目录](../CONTENTS.md) · [39 nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒](39-native-poll.md) →

> **本课目标**：手推同步屏障、异步消息、帧调度的先后顺序。在仓库根目录运行 `python3 tools/study.py show 09` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

普通消息等了很久，后来投的帧消息却先执行。把队列看成两次筛选：先选**允许通过**的候选，再看它是否**已经到点**。两个条件缺一不可。

> **源码范围**：Android SDK 35 rev 1。本课是旧链表路径，不能把 mMessages 的判断套在 DeliQueue 上。

## 先走调用链

```text
UI 请求遍历：ViewRootImpl.scheduleTraversals → 插入 barrier → 注册 CALLBACK_TRAVERSAL
VSYNC 路径：FrameDisplayEventReceiver.onVsync → 异步 Message ⇢ MessageQueue.next → run → doFrame
帧内：input → animation → insets animation → traversal → commit；doTraversal 移除屏障
```

```mermaid
sequenceDiagram
    participant A as ViewRootImpl
    participant B as 队列
    participant C as Choreographer
    participant D as Looper
    A->>B: 插入同步屏障
    A->>C: 预约 traversal
    C->>B: 帧信号置异步
    B-->>D: 选择已到期的异步消息
    D->>C: doFrame
    C->>A: doTraversal 移除屏障
```

## 对着源码推演

本课的链表是 API 35 对照路径。不要把 `mMessages` 视为所有 Android 版本的真实队头。对照 [DeliQueue 双堆实现](40-deliqueue.md) 时，把“有资格”和“已到点”两个条件保留下来，再观察它们从遍历变成了什么。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:2818-2823`

```java
// 导读：mTraversalScheduled 防止重复预约。保存 token 是为了稍后移除同一个屏障。
void scheduleTraversals() {
    if (!mTraversalScheduled) {
        mTraversalScheduled = true;
        mTraversalBarrier = mHandler.getLooper().getQueue().postSyncBarrier();
        mChoreographer.postCallback(
                Choreographer.CALLBACK_TRAVERSAL, mTraversalRunnable, null);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/MessageQueue.java:350-363`

```java
// 导读：从头开始检查。头部 target 为空表示屏障，跳过普通消息；异步候选仍要检查 when。
final long now = SystemClock.uptimeMillis();
Message prevMsg = null;
Message msg = mMessages;
if (msg != null && msg.target == null) {
    // Stalled by a barrier.  Find the next asynchronous message in the queue.
    do {
        prevMsg = msg;
        msg = msg.next;
    } while (msg != null && !msg.isAsynchronous());
}
if (msg != null) {
    if (now < msg.when) {
        // Next message is not ready.  Set a timeout to wake up when it is ready.
        nextPollTimeoutMillis = (int) Math.min(msg.when - now, Integer.MAX_VALUE);
```

先画一条已经排好的链表，时间均为 uptime 毫秒：`barrier → S(100) → A(130, async) → B(140, async)`。现在 120，S 虽到期但过不了屏障，A 有资格却还差 10。无其他唤醒时可按差值等待；130 取走 A，S 仍留在原位。若 A 的回调移除了屏障，等回调返回后 S 才有机会。若屏障前还有一条到期普通消息，它不在被挡住的区间。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/Choreographer.java:1378-1380`

```java
// 导读：把自身包装成回调，显式置异步；这里把纳秒时间戳换算到 Handler 使用的毫秒单位。
Message msg = Message.obtain(mHandler, this);
msg.setAsynchronous(true);
mHandler.sendMessageAtTime(msg, timestampNanos / TimeUtils.NANOS_PER_MS);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:2838-2841`

```java
// 导读：遍历开始时先清标记和移除屏障，并非整帧显示后才移除。
void doTraversal() {
    if (mTraversalScheduled) {
        mTraversalScheduled = false;
        mHandler.getLooper().getQueue().removeSyncBarrier(mTraversalBarrier);
```

主线程在当前 `doFrame` 里同步执行多个阶段。移除 barrier 只影响下次选取，不会打断正在执行的 traversal。屏障也不能抢占之前耗时 100 ms 的普通回调。60 Hz 的周期约 16.67 ms，120 Hz 约 8.33 ms，这只是周期，不是每个业务回调独占的预算。

### 队列没消息可交付，就一定会执行 IdleHandler 吗？

先限定 SDK 35 旧链表的 `next()`，不是第 40 课的 DeliQueue。一个指针指向**物理队头**，另一个局部变量可以跳过屏障去找异步候选；两者不是同一件事。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/MessageQueue.java:400-408`

```java
// 导读：空闲回调的条件读的是 mMessages，而非跳过屏障后选出的 msg。没有待运行 idler 时置 mBlocked，回到轮询。
if (pendingIdleHandlerCount < 0
        && (mMessages == null || now < mMessages.when)) {
    pendingIdleHandlerCount = mIdleHandlers.size();
}
if (pendingIdleHandlerCount <= 0) {
    // No idle handlers to run.  Loop and wait some more.
    mBlocked = true;
    continue;
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/MessageQueue.java:422-433`

```java
// 导读：回调返回 false 才从注册列表移除。返回 true 是下轮仍保留，不是要求在同一次空闲中忙循环。
boolean keep = false;
try {
    keep = idler.queueIdle();
} catch (Throwable t) {
    Log.wtf(TAG, "IdleHandler threw exception", t);
}

if (!keep) {
    synchronized (this) {
        mIdleHandlers.remove(idler);
    }
}
```

| 当前 uptime=120，首次检查 | 可交付任务 | 这条空闲判断 |
|---|---|---|
| 物理队头为空 | 无 | 可准备已注册的 idler |
| 队头是普通消息，when=160 | 无 | 也可能执行 idler |
| 队头是已生效屏障 100，后有普通 110、异步 160 | 无 | 队头已到期，不会仅因没有候选就进入 idler |

假设第二行的 idler 在主线程跑了 70 ms，消息即使 160 到期也要等到约 190 才能继续。空闲回调不是后台调度器。发送方也没有每次 enqueue 都唤醒：若阻塞中且新消息成为更早队头，615 行据 `mBlocked` 决定；屏障后插入异步消息时还要考虑前面是否已有更早异步候选。少一次无意义的 nativeWake 不等于少了一次投递。

## 设计模式与取舍

这里是事件循环加调度约束。Choreographer 把多个阶段组织到同一帧里，屏障不是锁。优先保障帧工作会影响普通消息的等待时间。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 候选选择与帧内顺序由不同对象负责。 |
| OCP | 回调扩展帧内工作，无需改轮询代码。 |
| LSP | 异步 Handler 会改变相对顺序，不能无条件替代普通 Handler。 |
| ISP | 业务观察帧只需 FrameCallback。 |
| DIP | 动画逻辑可依赖帧时钟抽象而非消息队列。 |
| LoD | 不要用反射操纵框架内部屏障。 |

## 易混点与验证

- **异步 Message 与后台工作**：前者可穿越屏障，仍在原 Looper 线程；Java/Kotlin 写法不改变这一点。
- **同步屏障与互斥锁**：前者筛选消息，不保护共享数据；无候选时可能继续等待唤醒。
- **验证（设备）**：对照 Perfetto 的主线程帧段与 Choreographer 回调，记 `mTraversalScheduled`、token 和执行栈。不要在应用里调用隐藏屏障 API；断点本身会破坏时序。

[闭卷练习 09](../exercises/09-message-queue.md) · ← [08 Handler：post 到底把什么交给了谁](08-handler.md) · [内容目录](../CONTENTS.md) · [39 nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒](39-native-poll.md) →
