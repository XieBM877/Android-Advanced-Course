# 14 · Service、BroadcastReceiver、ContentProvider：谁在主线程

← [13 ViewGroup：孩子为什么收到 CANCEL](13-touch.md) · [内容目录](../CONTENTS.md) · [45 InputDispatcher、ANR 与 SurfaceFlinger：三个时钟](45-input-anr.md) →

> **本课目标**：比较三种入口，定位阻塞与生命周期责任。在仓库根目录运行 `python3 tools/study.py show 14` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

把网络请求从 Activity 搬进 Service，界面还是卡。组件类型决定**系统如何找到你**，不自动决定某个方法跑在后台。对比同一应用进程的三条典型路径。

> **源码范围**：Android SDK 35 rev 1。只对比各自标出的系统入口，不把所有回调归为同一线程。

## 先走调用链

```text
启动型 Service：主线程 H → handleCreateService → onCreate；后续 handleServiceArgs → onStartCommand
清单 Receiver：主线程 H → handleReceiver → onReceive → 同步完成或移交 PendingResult
Provider：安装时 attachInfo → onCreate；查询时 ContentResolver → 本地接口或 IPC → Transport.query → 实现 query
```

```mermaid
sequenceDiagram
    participant A as 系统
    participant B as 主线程
    participant C as Service
    participant D as Receiver
    participant E as 跨进程调用者
    participant F as Provider
    A->>B: Service 启动命令
    B->>C: onStartCommand
    A->>B: 清单广播
    B->>D: onReceive
    E->>F: 另一路 query 可从 Binder 线程进入
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:5144-5148`

```java
// 导读：框架按任务移除标记区分正常启动命令与 onTaskRemoved。这里没有替业务创建工作线程。
int res;
if (!data.taskRemoved) {
    res = s.onStartCommand(data.args, data.flags, data.startId);
} else {
    s.onTaskRemoved(data.args);
```

Service 活着时再次 start 可能只收到新的 startId，而非重走创建。异步处理多个启动请求时，较早任务完成不应随意停止较新的任务；可按语义使用 `stopSelfResult(startId)`，并自行协调仍在执行的工作。远端 bound service 的 Binder 方法另看第 10 课，不要从生命周期回调外推。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:4770-4772`

```java
// 导读：先交给 Receiver 一个 PendingResult 再调用 onReceive。这里限定清单接收路径。
receiver.setPendingResult(data);
receiver.onReceive(context.getReceiverRestrictedContext(),
        data.intent);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/content/BroadcastReceiver.java:433-435`

```java
// 导读：goAsync 取走完成凭据、清掉框架稍后检查的槽；它不会执行你的后台代码。
public final PendingResult goAsync() {
    PendingResult res = mPendingResult;
    mPendingResult = null;
```

返回后，`ActivityThread.java:4786` 检查 receiver 是否还留着结果。用 goAsync 的一方承担及时 finish 的义务。Java 可在 worker 的 finally 调用 `finish()`；Kotlin 也一样，还要照顾投递被拒绝、任务没启动等分支。动态注册可指定调度 Handler，不能一概说全部 Receiver 永远主线程。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/content/ContentProvider.java:294-297`

```java
// 导读：查询桥接把参数与取消信号交给实现。别把安装 onCreate 的线程外推给 query。
try {
    return mInterface.query(
            uri, projection, queryArgs,
            CancellationSignal.fromTransport(cancellationSignal));
```

Provider 的 `attachInfo` 在第 11 课安装阶段调用 `onCreate`。普通本地查询可能直接运行于调用线程，跨进程调用则可能在 Provider 进程的不同 Binder 线程并发进入。调用方主线程做同步远程查询仍可能阻塞。共享缓存需要并发策略，返回的 Cursor 由使用方关闭。

### goAsync 拿走的究竟是什么？

将 `BroadcastReceiver.goAsync()` 与框架调用 `onReceive` 返回后的这几行连读。假设 `data` 是本次分发的 PendingResult，先前已通过 `setPendingResult(data)` 放入接收器。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:4786-4789`

```java
// 导读：同步分支返回时若凭据仍在，框架代为 finish。goAsync 清空的正是这里检查的槽。
    if (receiver.getPendingResult() != null) {
        data.finish();
    }
}
```

| 路径 | onReceive 返回时的槽 | 谁负责本次正常完成 |
|---|---|---|
| 同步处理，不调 goAsync | 仍持有 data | 框架 |
| goAsync 后成功提交给 worker | 空 | worker 在 finally 中完成 |
| goAsync 后执行器拒绝 | 空 | 尚未交接成功，接收器在拒绝路径收尾 |

容易漏掉的是第三行：即使 worker 写了完美的 finally，任务没开始就永远执行不到。若用第 03 课的静默丢弃策略，甚至可能没有异常供调用者识别。选择有明确接受或拒绝信号的执行方式，并为这一份凭据指定唯一的完成方。若等待的是下一次联网，把责任交给可持久化工作，而不是一直握着广播凭据。

## 设计模式与取舍

组件回调体现控制反转；PendingResult 像明确交接的完成凭据，Provider 是结构化数据访问边界。延迟完成换来灵活性，同时引入超时与泄漏责任。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 组件接入、执行调度和持久化分开。 |
| OCP | 新增工作实现不改系统入口协议。 |
| LSP | 异步实现也必须履行 finish 或关闭约定。 |
| ISP | 只读查询不要求调用方持有写入能力。 |
| DIP | 让组件调用可替换的业务用例。 |
| LoD | 不要让 Receiver 去找某个 Activity 实例完成任务。 |

## 易混点与验证

- **前台 Service 与前台线程**：进程优先级、用户可见通知不是调度器。
- **goAsync 与持久工作**：前者仍有时间限制，不能保证跨进程重建继续；符合约束的延迟持久任务看第 28 课。
- **验证（设备）**：只在自有调试组件打印线程与 PID。分别从 worker 和远端查询同一 Provider；模拟 executor 拒绝，确认每次取出的凭据有唯一完成路径。

[闭卷练习 14](../exercises/14-components.md) · ← [13 ViewGroup：孩子为什么收到 CANCEL](13-touch.md) · [内容目录](../CONTENTS.md) · [45 InputDispatcher、ANR 与 SurfaceFlinger：三个时钟](45-input-anr.md) →
