# 39 · nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒

← [09 MessageQueue 与 Choreographer：到点为何还不跑](09-message-queue.md) · [内容目录](../CONTENTS.md) · [40 Android 17 DeliQueue：从共享链表到 CAS 栈和双堆](40-deliqueue.md) →

> **本课目标**：穿过 JNI、libutils、bionic、eventfd 和 epoll 等待队列。在仓库根目录运行 `python3 tools/study.py show 39` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

ANR 栈顶是 `MessageQueue.nativePollOnce`，是不是主线程在 native 死锁？先把它当作一张照片：这**一刻**可能只是在等下一件事。要理解的不是空循环，而是怎样让线程在无事时不占 CPU、有事时又不会睡过头。

> **源码范围**：Android 17 QPR2 · frameworks/base、Android 17 QPR2 · system/core、Android 17 QPR2 · bionic、Android Common Kernel 6.18。平台与内核分别锁定提交，不能据此认定某台设备运行此组合。

## 先走调用链

```text
UI：Looper.loopOnce → MessageQueue.next → nextDeliQueue → nativePollOnce → JNI → NativeMessageQueue::pollOnce
native：android::Looper::pollOnce → pollInner → epoll_wait → bionic epoll_pwait64 → __epoll_pwait
Linux：do_epoll_pwait → do_epoll_wait → ep_poll → 等待队列或返回就绪事件
写者：nativeWake → Looper::wake → write(eventfd) ⇢ eventfd_write → ep_poll_callback → 调度唤醒
UI：epoll 返回 → awoken 读计数 → Java nextMessage 重新选取 → Handler.dispatchMessage
```

```mermaid
sequenceDiagram
    participant A as UI线程
    participant B as JNI
    participant C as nativeLooper
    participant D as Linux
    participant E as 发送线程
    participant F as eventfd
    A->>B: nativePollOnce 传超时
    B->>C: pollInner
    C->>D: epoll_wait 进入内核
    D->>D: 无就绪则加入等待队列
    E->>E: 先发布更早的消息
    E->>F: write 加一
    F->>D: EPOLLIN 回调加入就绪链
    D-->>C: 调度后返回就绪事件
    C->>F: read 清计数
    C-->>A: 返回 Java 重选候选
```

## 对着源码推演

### 1. 两个 Looper，不是两条线程

第 08、09 课用 SDK 35 的链表说明 Handler 协议。本课沿 `android17-qpr2-release` 中选用 DeliQueue 的路径下钻，内核以独立的 Android Common Kernel `android17-6.18` 为样本，不声称所有设备都运行这个内核。Java Looper 选 Java Message；C++ Looper 还管 fd 和 native 事件；JNI 只是同一线程越过语言边界，**不是 Binder IPC**。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java:782-796`

```java
// 导读：首轮以零超时进入；等待前可能 flush Binder 缓冲。poll 返回之后才由 Java 查找真正能投递的消息。
mNextPollTimeoutMillis = 0;
int pendingIdleHandlerCount = -1; // -1 only during first iteration
while (true) {
    if (mNextPollTimeoutMillis != 0) {
        Binder.flushPendingCommands();
    }

    // TODO: mMessageDirectlyQueued = false; when implementing direct enqueue
    nativePollOnce(ptr, mNextPollTimeoutMillis);

    Message msg = nextMessage(false, false);
    if (msg != null) {
        msg.markInUse();
        decAndTraceMessageCount();
        return msg;
```

`0` 表示不等，正数是最多尝试等待这么多毫秒，`-1` 是 epoll 接口可表示的无限等待。不要把第三条直接套给所有 Java 实现：这份 DeliQueue 空候选使用 `INDEFINITE_TIMEOUT_MS` 的有限大值（第 568 行为 600,000,000 ms）。native 自己还有定时事件，`pollInner` 在 212–217 行可能进一步缩短超时。主线程很忙时，即使超时为 0，返回后也可能还有 native 回调先处理。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/jni/android_os_MessageQueue.cpp:223-231`

```cpp
// 导读：jlong 是 native 对象地址的载体；poll 和 wake 取回同一类对象，方向正好相反。
static void android_os_MessageQueue_nativePollOnce(JNIEnv* env, jobject obj,
        jlong ptr, jint timeoutMillis) {
    NativeMessageQueue* nativeMessageQueue = reinterpret_cast<NativeMessageQueue*>(ptr);
    nativeMessageQueue->pollOnce(env, obj, timeoutMillis);
}

static void android_os_MessageQueue_nativeWake(JNIEnv* env, jclass clazz, jlong ptr) {
    NativeMessageQueue* nativeMessageQueue = reinterpret_cast<NativeMessageQueue*>(ptr);
    nativeMessageQueue->wake();
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/jni/android_os_MessageQueue.cpp:123-128`

```cpp
// 导读：暂存当前 JNI 环境和 Java 对象，便于本轮 fd 回调使用。不是把 Java Message 复制进内核。
void NativeMessageQueue::pollOnce(JNIEnv* env, jobject pollObj, int timeoutMillis) {
    mPollEnv = env;
    mPollObj = pollObj;
    mLooper->pollOnce(timeoutMillis);
    mPollObj = NULL;
    mPollEnv = NULL;
```

### 2. 先安装门铃，再谈睡眠

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:85-86`

```cpp
// 导读：初值为零，非阻塞且 exec 时关闭。eventfd 是带内核计数器的文件描述符，不是装 Runnable 的管道。
mWakeEventFd.reset(eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC));
LOG_ALWAYS_FATAL_IF(mWakeEventFd.get() < 0, "Could not make wake event fd: %s", strerror(errno));
```

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:135-139`

```cpp
// 导读：epoll 实例监视门铃的可读事件；特殊序号让返回路径认得这是 wake 而非普通 fd。
mEpollFd.reset(epoll_create1(EPOLL_CLOEXEC));
LOG_ALWAYS_FATAL_IF(mEpollFd < 0, "Could not create epoll instance: %s", strerror(errno));

epoll_event wakeEvent = createEpollEvent(EPOLLIN, WAKE_EVENT_FD_SEQ);
int result = epoll_ctl(mEpollFd.get(), EPOLL_CTL_ADD, mWakeEventFd.get(), &wakeEvent);
```

`epoll_ctl(ADD)` 建立关注关系。内核通过目标文件的 poll 机制登记通知；就绪时把对应观察项放到可交付集合。兴趣集合不等于就绪集合。不能说 epoll 每次扫描所有 Java 消息，也不能把所有负载下的总成本都说成 O(1)。

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:238-248`

```cpp
// 导读：在锁中取 fd 与额外请求情况，离开小锁才等待。开启优化、原始超时为零且无其他请求时可跳过 syscall。
{
    std::scoped_lock _l(mLock);
    epollFd = mEpollFd.get();
    hasRequests = !mRequests.empty();
}

if (!sSkipEpollWaitIfPossible || originalTimeout != 0 || hasRequests) {
    // We are about to idle.
    std::atomic_store_explicit(&mPolling, true, std::memory_order_relaxed);

    eventCount = epoll_wait(epollFd, eventItems, EPOLL_MAX_EVENTS, timeoutMillis);
```

若持有保护注册表的锁长时间睡眠，其他线程可能不能及时添加观察项。跳过零超时轮询可以少一次内核往返，但有额外 fd 时不能简单跳过，否则持续的 Java 流量可能让 I/O 回调饥饿。

**源码 · android17-qpr2-release @ 1e1721d77f01**　`bionic!libc/bionic/sys_epoll.cpp:86-88`

```cpp
// 导读：用户态调用 epoll_wait，在这份 bionic 中实际向下走的是 epoll_pwait 家族。
int epoll_wait(int fd, struct epoll_event* events, int max_events, int timeout) {
  return epoll_pwait64(fd, events, max_events, timeout, nullptr);
}
```

**源码 · android17-qpr2-release @ 1e1721d77f01**　`bionic!libc/bionic/sys_epoll.cpp:57-59`

```cpp
// 导读：继续调用底层包装器。因而 trace 写 epoll_pwait 并不反驳上一行 C++ 的函数名。
int epoll_pwait64(int fd, epoll_event* events, int max_events, int timeout, const sigset64_t* ss) {
  return __epoll_pwait(fd, events, max_events, timeout, ss, sizeof(*ss));
}
```

### 3. Linux 何时真正让出 CPU？

**源码 · android17-6.18 @ ec1328629824**　`linux!fs/eventpoll.c:2527-2535`

```c
// 导读：do_epoll_pwait 处理信号掩码路径后复用 do_epoll_wait；后者取 eventpoll 私有数据再调 ep_poll。
error = set_user_sigmask(sigmask, sigsetsize);
if (error)
	return error;

error = do_epoll_wait(epfd, events, maxevents, to);

restore_saved_sigmask_unless(error == -EINTR);

return error;
```

**源码 · android17-6.18 @ ec1328629824**　`linux!fs/eventpoll.c:2047-2057`

```c
// 导读：已设置可中断睡眠状态，在受保护区再查一次。只有没就绪才挂到等待队列，释放自旋锁以后才调度等待。
eavail = ep_events_available(ep);
if (!eavail)
	__add_wait_queue_exclusive(&ep->wq, &wait);

spin_unlock_irq(&ep->lock);

if (!eavail)
	timed_out = !ep_schedule_timeout(to) ||
		!schedule_hrtimeout_range(to, slack,
					  HRTIMER_MODE_ABS);
__set_current_state(TASK_RUNNING);
```

`ep_poll` 先尝试就绪路径，零超时可以直接返回；非零且没事做才来到这里。线程把“我准备睡”公示给唤醒方，在锁内复查，避免检查和登记之间恰好来了事件。`schedule_hrtimeout_range` 允许等待截止时间或被更早唤醒；睡眠线程不需要在用户态不断读取时间。内核返回后也要再看状态，处理超时、信号打断和并发消费。`TASK_RUNNING` 表示有运行资格，不保证立刻获得 CPU。

### 4. 一条新消息怎样让 UI 醒来？

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:418-424`

```cpp
// 导读：只写 8 字节的 1。EAGAIN 在计数已无法继续增加时不当成普通致命错误，此时 fd 已可读。
uint64_t inc = 1;
ssize_t nWrite = TEMP_FAILURE_RETRY(write(mWakeEventFd.get(), &inc, sizeof(uint64_t)));
if (nWrite != sizeof(uint64_t)) {
    if (errno != EAGAIN) {
        LOG_ALWAYS_FATAL("Could not write wake signal to fd %d (returned %zd): %s",
                         mWakeEventFd.get(), nWrite, strerror(errno));
    }
```

**源码 · android17-6.18 @ ec1328629824**　`linux!fs/eventfd.c:270-276`

```c
// 导读：这是用户 write 对应的 eventfd_write 路径，不要把内核内部使用的 eventfd_signal 当成它的函数名。
if (likely(res > 0)) {
	ctx->count += ucnt;
	current->in_eventfd = 1;
	if (waitqueue_active(&ctx->wqh))
		wake_up_locked_poll(&ctx->wqh, EPOLLIN);
	current->in_eventfd = 0;
}
```

**源码 · android17-6.18 @ ec1328629824**　`linux!fs/eventpoll.c:1312-1316`

```c
// 导读：普通分支把尚未链接的项放入就绪链；并发扫描还有溢出列表路径。
} else if (!ep_is_linked(epi)) {
	/* In the usual case, add event to ready list. */
	list_add_tail(&epi->rdllink, &ep->rdllist);
	ep_pm_stay_awake_rcu(epi);
}
```

**源码 · android17-6.18 @ ec1328629824**　`linux!fs/eventpoll.c:1339-1343`

```c
// 导读：唤醒的是等 epoll 实例的线程。内核不会调用 Handler 或知道 message.what。
	if (sync)
		wake_up_sync(&ep->wq);
	else
		wake_up(&ep->wq);
}
```

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:433-435`

```cpp
// 导读：消费的是累计计数，真正的消息仍在 Java 结构里。没有 EFD_SEMAPHORE 时一次成功读可取走当前累计值。
    uint64_t counter;
    TEMP_FAILURE_RETRY(read(mWakeEventFd.get(), &counter, sizeof(uint64_t)));
}
```

**手推两个容易误判的窗口**：当前 uptime=100，原候选 300，150 时投进一个 160 到期、允许通过的任务。若已睡，门铃让 poll 提早返回；若写发生在进入 syscall 前，计数会保留，后续轮询能看到可读。150 时醒来并不意味着能提前执行 160 的任务，还需等约 10 ms。连续三次 write 可能合成一次 read，三条消息仍各自受时间与屏障检查。第 41 课专门证明：为什么 Java 端知道何时需要写门铃。

### poll 返回一次，如何判断是门铃、超时还是别的 fd？

前面选的是发送线程写 eventfd 的路径。实际调试还要核对 `pollInner` 的返回分类，否则看到一次 syscall 返回，容易错算成一次 Java 消息被唤醒。

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:265-280`

```cpp
// 导读：eventCount 为负时先区别 EINTR 和其他错误；为零会走超时结果分支。这里的计数也可能来自上文跳过 syscall 的快速路径。
    if (eventCount < 0) {
        if (errno == EINTR) {
            goto Done;
        }
        ALOGW("Poll failed with an unexpected error: %s", strerror(errno));
        result = POLL_ERROR;
        goto Done;
    }

    // Check for poll timeout.
    if (eventCount == 0) {
#if DEBUG_POLL_AND_WAKE
        ALOGD("%p ~ pollOnce - timeout", this);
#endif
        result = POLL_TIMEOUT;
        goto Done;
```

**源码 · android17-qpr2-release @ f27a8b52f9bf**　`utils!libutils/Looper.cpp:288-298`

```cpp
// 导读：正数表示有就绪事件。用 data.u64 的内部序号识别门铃，普通请求则另查注册表；只有门铃的可读分支进入 awoken。
for (int i = 0; i < eventCount; i++) {
    const SequenceNumber seq = eventItems[i].data.u64;
    uint32_t epollEvents = eventItems[i].events;
    if (seq == WAKE_EVENT_FD_SEQ) {
        if (epollEvents & EPOLLIN) {
            awoken();
        } else {
            ALOGW("Ignoring unexpected epoll events 0x%x on wake event fd.", epollEvents);
        }
    } else {
        const auto& request_it = mRequests.find(seq);
```

例如 Java 正准备等到 200，时刻 150 有另一个已注册输入 fd 就绪。此时可以先处理该 fd 的回调，原先 200 才到期的 Message 不会因此提前执行。反过来，Java 连续处理多个已到期消息时，优化分支可能连实际的零超时 syscall 都跳过。**统计 epoll 次数、门铃读次数、Handler 分发次数，三列本来就不必相等。**

源码追踪时分清 `eventCount`、`pollInner` 的内部结果和 Java JNI 入口：后者在本例返回 void，Java 不会从 native 返回值里取出要执行的 Runnable。用本机 Linux 实验能验证计数行为，无法据此证明 libutils 对普通 fd 的回调次数。

## 设计模式与取舍

Reactor 让 fd 就绪与超时共用等待入口；eventfd 把“值得重新算一下”的通知和实际任务数据分开。收益是空闲时不忙等，同时接收跨线程信号；代价是每次必要唤醒都有 syscall 和调度成本。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | Java 选消息，native 管多路等待，内核管就绪与调度。 |
| OCP | 增加 fd 监听不必为每个资源再开一条等待线程。 |
| LSP | 替代唤醒器必须保留先写后等也可见的性质。 |
| ISP | 发送方只发 wake，不需要持有消费回调表。 |
| DIP | 上层依赖可唤醒等待语义，不依赖具体 syscall 名称。 |
| LoD | 业务只通过 Handler 与公开回调工作，别读写 native 指针。 |

## 易混点与验证

- **就绪与执行**：fd 可读、线程 Runnable、真正 Running、开始 dispatch 是四个时刻。量错一个会把调度延迟算成业务耗时。
- **等待与死锁**：长期空闲采样命中 poll 很正常；若明确有过期可投递任务而线程仍睡，再查屏障、时钟、唤醒和队列状态。
- **验证**：在支持相应事件的设备用 Perfetto 对齐 `sched_waking`、`sched_switch`、自有 post/run trace 与输入事件；不要把 nativePollOnce 的单张堆栈当耗时统计。另有 [Linux 最小复现](../labs/README.md)，仅验证 fd 计数和唤醒，不冒充 Android 全链运行。

[闭卷练习 39](../exercises/39-native-poll.md) · ← [09 MessageQueue 与 Choreographer：到点为何还不跑](09-message-queue.md) · [内容目录](../CONTENTS.md) · [40 Android 17 DeliQueue：从共享链表到 CAS 栈和双堆](40-deliqueue.md) →
