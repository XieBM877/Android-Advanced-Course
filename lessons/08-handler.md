# 08 · Handler：post 到底把什么交给了谁

← [38 withContext 与 Main.immediate：在哪个栈恢复](38-dispatcher.md) · [内容目录](../CONTENTS.md) · [09 MessageQueue 与 Choreographer：到点为何还不跑](09-message-queue.md) →

> **本课目标**：把 02 的线程局部变量接到真实主线程消息循环。在仓库根目录运行 `python3 tools/study.py show 08` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

后台请求结束后，`Handler(Looper.getMainLooper()).post { render() }` 为什么能回到 UI？不是 Runnable 自己认识主线程，而是它进了一个只有主线程正在消费的队列。把“谁发”“送到哪”“谁处理”拆成三个问题。

> **源码范围**：Android SDK 35 rev 1。这里只读 Handler 的公开投递路径；09 讲旧队列，39–41 对读 Android 17。

## 先走调用链

```text
发送线程：Handler.post → getPostMessage → sendMessageDelayed → sendMessageAtTime → enqueueMessage
队列边界：MessageQueue.enqueueMessage ⇢ 主线程 Looper.loop → loopOnce → MessageQueue.next
主线程：msg.target.dispatchMessage → Runnable.run 或 Callback.handleMessage 或 Handler.handleMessage
```

```mermaid
sequenceDiagram
    participant A as 发送线程
    participant B as Handler
    participant C as MessageQueue
    participant D as Looper
    participant E as Runnable
    A->>B: post 传入 Runnable
    B->>C: 设置 callback 与 target 后入队
    D->>C: next 取可交付消息
    C-->>D: 返回 Message
    D->>B: dispatchMessage
    B->>E: 在目标线程 run
```

## 对着源码推演

本课先把 Java 入口读通。继续按 [09 · SDK 35 候选筛选](09-message-queue.md) → [39 · JNI、epoll 与 Linux](39-native-poll.md) → [40 · Android 17 DeliQueue](40-deliqueue.md) → [41 · 防丢唤醒](41-wake-race.md) 下钻。**调用 Handler 的方式相同，不意味着 MessageQueue 内部结构相同。**

### 1. 先找到真正过队列的东西

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Handler.java:435-437`

```java
// 导读：post 的零延迟也是发消息，不是直接调用 r.run()。
public final boolean post(@NonNull Runnable r) {
   return  sendMessageDelayed(getPostMessage(r), 0);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Handler.java:944-948`

```java
// 导读：obtain 可复用 Message；callback 是这条消息的动作，不是 Handler 构造时传的 Callback。
private static Message getPostMessage(Runnable r) {
    Message m = Message.obtain();
    m.callback = r;
    return m;
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Handler.java:781-787`

```java
// 导读：target 是收件 Handler。mAsynchronous 标记影响下一课的队列筛选，不创建线程。
msg.target = this;
msg.workSourceUid = ThreadLocalWorkSource.getUid();

if (mAsynchronous) {
    msg.setAsynchronous(true);
}
return queue.enqueueMessage(msg, uptimeMillis);
```

构造时指定的 Looper 决定队列。第 02 课的 ThreadLocal 让每条已 prepare 的线程找到自身 Looper；此处可以显式指定别的线程的 Looper。多只 Handler 能共享一个队列，靠 `target` 找回收件人。发送者并没有把整段线程栈“移动”过去。`post` 的布尔值报告入队是否成功，队列退出后可失败；入队后也可能被删除或因退出而不执行。

### 2. 再看消费端怎样做选择

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Looper.java:189-193`

```java
// 导读：next 可能等待；返回 null 是退出信号，不是当前瞬间暂时没事做。
Message msg = me.mQueue.next(); // might block
if (msg == null) {
    // No message indicates that the message queue is quitting.
    return false;
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Looper.java:230-235`

```java
// 导读：这一行是普通同步调用，回调未返回前，这个 Looper 不能继续处理下一条。
long origWorkSource = ThreadLocalWorkSource.setUid(msg.workSourceUid);
try {
    msg.target.dispatchMessage(msg);
    if (observer != null) {
        observer.messageDispatched(token, msg);
    }
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Handler.java:98-109`

```java
// 导读：先查消息自带的 callback，再问 Handler 的 mCallback；只有后一层能用 true 截断兜底。
public void dispatchMessage(@NonNull Message msg) {
    if (msg.callback != null) {
        handleCallback(msg);
    } else {
        if (mCallback != null) {
            if (mCallback.handleMessage(msg)) {
                return;
            }
        }
        handleMessage(msg);
    }
}
```

给同一个 Handler 配上构造 Callback 并覆写 handleMessage。投 `post(R)` 只跑 R；投 `what=7` 的普通消息，若 Callback 返回 false，才继续覆写方法。**一个返回 false 不是把消息再放回队列。** Java 对应 `new Handler(Looper.getMainLooper()).post(r)`，Kotlin 尾随 lambda 只是 Runnable 的 SAM 转换。

### 3. 把耗时拆成两个指标

例如 uptime 100 投递，延迟 20，已有回调跑到 155，目标回调在 155–160 执行。排队到开始共 55，超过期望时刻 35，自身运行 5。优化最后 5 并不能消除前 35。`uptimeMillis` 不计深睡，比较时间要用同一时钟。列表页销毁后，延迟消息还可能通过 Runnable 捕获旧 View；取消时保留同一实例，已经在跑的动作还要检查 owner。

### 为什么 postDelayed 过了截止时间没跑，removeCallbacks 也可能删不掉？

SDK 35 的链条里缺一环就会把“延迟”理解错。参数 delay 是相对量，写进队列的是本机 uptime 对应的绝对时刻；这个时刻只是最早有资格被选择的时间，不是系统承诺的执行时刻。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Handler.java:702-707`

```java
// 导读：负数归零再加 uptime。传负数没有插队效果，也不等于调用 sendMessageAtFrontOfQueue。
public final boolean sendMessageDelayed(@NonNull Message msg, long delayMillis) {
    if (delayMillis < 0) {
        delayMillis = 0;
    }
    return sendMessageAtTime(msg, SystemClock.uptimeMillis() + delayMillis);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/MessageQueue.java:871-880`

```java
// 导读：这里展示连续匹配的队首删除。判断的是同一 Handler 和同一 Runnable 引用，带非空 token 时还需同一 token；后续节点另有摘链循环。
while (p != null && p.target == h && p.callback == r
       && (object == null || p.obj == object)) {
    Message n = p.next;
    mMessages = n;
    if (p.isAsynchronous()) {
        mAsyncMessageCount--;
    }
    p.recycleUnchecked();
    p = n;
}
```

教学输入：两个 `Handler` H1、H2 共用一个 Looper，队列依次为 `(H1,R,X)`、`(H2,R,X)`、`(H1,R,Y)`。`H1.removeCallbacks(R,X)` 只删第一条。若改为 `H1.removeCallbacks(R)`，它可以删掉 H1 的两条，但仍碰不到 H2 的。Java 的 `new Runnable` 和 Kotlin 两处看起来相同的 lambda 都不应被当作可靠的同一身份。推荐把要撤销的对象保存在字段中。

另一个窗口是消息已从队列取走。此时即使 Handler、R 和 X 全都匹配，扫描也找不到正在执行的回调。页面重建的可靠方案是既撤销未派发动作，又在真正写 UI 时检查这一轮 owner 或请求版本，不能把删除 API 当作中断。

## 设计模式与取舍

Message 携带命令，Looper 像事件循环，Handler 是分发点。回调与覆写提供扩展，不应把三个分支误说成三个线程。串行简化 UI 一致性，代价是长任务阻塞后续所有处理。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 队列管候选，Looper 驱动，Handler 解释内容。 |
| OCP | 新增 Runnable 无须改 Looper。 |
| LSP | 自定义 Handler 覆写 dispatch 时须保留预期的 post 语义。 |
| ISP | 一次动作只需 Runnable，不必实现整套业务协议。 |
| DIP | 业务可注入 main executor，减少对 Android 静态入口的依赖。 |
| LoD | 发送者不应写 Message 链表或直接摸别人的队列。 |

## 易混点与验证

- **post 与直接调用**：在主线程再 post 也先入队；直接调用 `dispatchMessage` 则在当前调用线程，不会帮你切线程。
- **死循环与 ANR**：空闲阻塞是正常现象；关键是有工作时能否按要求响应，不能只看栈顶 `nativePollOnce`。
- **验证（设备）**：分别断在 post、enqueueMessage、loopOnce 的 dispatch 行和业务 run。记线程、`msg.target` 与 `msg.callback`，再用普通消息比较。避免暂停主线程过久导致人为超时。

[闭卷练习 08](../exercises/08-handler.md) · ← [38 withContext 与 Main.immediate：在哪个栈恢复](38-dispatcher.md) · [内容目录](../CONTENTS.md) · [09 MessageQueue 与 Choreographer：到点为何还不跑](09-message-queue.md) →
