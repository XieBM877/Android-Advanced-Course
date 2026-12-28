# 42 · Zygote、AMS、进程绑定：冷启动到底冷在哪

← [11 ActivityThread：从进程绑定到 Activity.onCreate](11-activity.md) · [内容目录](../CONTENTS.md) · [43 ATMS 与 WMS：启动成功为什么还没有首帧](43-atms.md) →

> **本课目标**：把进程创建与 Activity 实例化分开计时。在仓库根目录运行 `python3 tools/study.py show 42` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

用户点图标到 Application.onCreate 之间的空白，不全是业务代码。先确认系统能否复用目标进程。这里只走普通应用从 Zygote 派生的路径，不把 USAP、WebView 或隔离进程强行串进来。

> **源码范围**：Android 17 QPR2 · frameworks/base。

## 先走调用链

```text
系统进程：ActivityTaskSupervisor.startSpecificActivity → 无可用进程 → startProcessAsync → AMS 与 ProcessList
进程请求：Process.start → Zygote 通信 → ZygoteConnection → forkAndSpecialize → 子进程 handleChildProc
应用：ZygoteInit.zygoteInit → 运行时入口 → ActivityThread.main → attach ⇢ AMS.attachApplicationLocked → bindApplication
```

```mermaid
sequenceDiagram
    participant A as ATMS
    participant B as AMS
    participant C as ProcessList
    participant D as Zygote
    participant E as 应用进程
    A->>B: 目标进程不可用
    B->>C: 登记本次启动序列
    C->>D: 请求派生应用
    D->>E: 子分支初始化并执行入口
    E->>B: attach 回传接口和序列
    B-->>E: bindApplication
```

## 对着源码推演

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/am/ProcessList.java:2155-2162`

```java
// 导读：开始一次启动时先分配序号并登记 pending。进程名描述身份，startSeq 区分这一轮尝试。
final long startSeq = ++mProcStartSeqCounter;
synchronized (mProcLock) {
    app.setStartSeq(startSeq);
}
app.setStartParams(uid, hostingRecord, seInfo, startUptime, startElapsedTime);
app.setUsingWrapper(invokeWith != null
        || Zygote.getWrapProperty(app.processName) != null);
mPendingStarts.put(startSeq, app);
```

如果第一次启动还在进行，系统已发起第二次，旧启动的迟到结果不能错配到新请求。后文用 `ProcessList.isProcStartValidLocked` 的 3018–3029 行区分记录身份、等待状态和启动代次。这个问题与第 32 课拒绝过期响应类似，但执行者是系统而非页面。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`z!core/java/com/android/internal/os/ZygoteConnection.java:250-254`

```java
// 导读：派生时携带 uid、组、运行时与挂载等配置。fork 的意义不只是复制一份普通 Java 对象。
pid = Zygote.forkAndSpecialize(parsedArgs.mUid, parsedArgs.mCgroupUid,
        parsedArgs.mGid, parsedArgs.mGids, parsedArgs.mRuntimeFlags, rlimits,
        parsedArgs.mMountExternal, parsedArgs.mSeInfo, parsedArgs.mNiceName,
        fdsToClose, fdsToIgnore, parsedArgs.mStartChildZygote,
        parsedArgs.mInstructionSet, parsedArgs.mAppDataDir,
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`z!core/java/com/android/internal/os/ZygoteConnection.java:263-270`

```java
// 导读：子进程关掉不应继续使用的服务端资源，进入 handleChildProc；父进程还要继续受理请求。
zygoteServer.setForkChild();

zygoteServer.closeServerSocket();
IoUtils.closeQuietly(serverPipeFd);
serverPipeFd = null;

return handleChildProc(parsedArgs, childPipeFd,
        parsedArgs.mStartChildZygote);
```

Zygote 预加载可共享内容，fork 后借写时复制减少初期物理复制。子进程写私有页可能增加内存占用，不能从共享起点推出进程能互相改普通 Java 静态变量。fork 也不等于每次冷启动都重新加载所有基础类。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!core/java/android/app/ActivityThread.java:9868-9874`

```java
// 导读：主 Looper 准备好再 attach。ActivityThread 是协调对象，并不是这里再 new 出来的 Thread。
Looper.prepareMainLooper();

ActivityThread thread = new ActivityThread();
thread.attach(false, startSeq);

if (sMainThreadHandler == null) {
    sMainThreadHandler = thread.getHandler();
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`z!services/core/java/com/android/server/am/ActivityManagerService.java:5982-5986`

```java
// 导读：服务端从 Binder 事务取调用方身份，不能只相信客户端传进来的进程名。
int callingPid = Binder.getCallingPid();
final int callingUid = Binder.getCallingUid();
final long origId = Binder.clearCallingIdentity();
attachApplicationLocked(thread, callingPid, callingUid, startSeq);
Binder.restoreCallingIdentity(origId);
```

AMS 有了应用线程接口才可以下发绑定工作。`ActivityManagerService.java:5877` 见 bindApplication。第 11 课是另一版本客户端的对照阅读，不把其行号强行拼进本次 QPR2 栈。Kotlin 顶层初始化也要按真实首次使用时机计费。

### 两次启动都叫同一个进程名，系统怎样拒绝旧结果？

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/am/ProcessList.java:3018-3029`

```java
// 导读：isProcStartValidLocked 不只看序列。记录身份不匹配、不再等待启动、当前代次更新都能产生失效理由。比较是大于，而非把所有不等都判为同一原因。
if (mProcessNames.get(app.processName, app.uid) != app) {
    if (sb == null) sb = new StringBuilder();
    sb.append("No entry in mProcessNames;");
}
if (!app.isPendingStart()) {
    if (sb == null) sb = new StringBuilder();
    sb.append("pendingStart=false;");
}
if (app.getStartSeq() > expectedStartSeq) {
    if (sb == null) sb = new StringBuilder();
    sb.append("seq=" + app.getStartSeq() + ",expected=" + expectedStartSeq + ";");
}
```

沿普通进程启动举例。系统先登记 `startSeq=41`，结果在路上；之后同一进程名和 UID 又登记 42。现在 41 的结果回来，至少有两种不同情况：

1. 还是同一条记录，当前序列已为 42，`42 > 41`，旧请求过时。
2. 进程表已换成新的记录，即使你只在日志里看到相同进程名，按对象身份检查仍会失败。若 pending 已结束，也不能把迟到的成功重复提交。

不要把 `ProcessList.java:2742` 之后受 flag 控制的 app zygote PID 归属检查画成所有启动的必经路径。这里核的是业务上哪一轮启动仍有效；另一个检查关注 PID 现在归谁。回看第 32 课，屏幕 ID 和请求代次也不能彼此代替。

## 设计模式与取舍

Zygote 体现预初始化与派生复用；AMS 用注册与回调衔接异步启动。降低重复初始化的代价是更复杂的身份、进程隔离与过期结果检查。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 进程派生不负责首屏渲染。 |
| OCP | 不同宿主可选择不同启动路径。 |
| LSP | 更换启动方式仍须正确 attach 身份。 |
| ISP | 应用通过系统契约注册，不拿进程表。 |
| DIP | 初始化任务依赖进程角色而不是固定 PID。 |
| LoD | 不从页面直接控制 Zygote。 |

## 易混点与验证

- **冷进程与新页面**：应用可能因 Provider 已驻留，首次点图标也不代表首次派生。
- **PID 与本轮启动**：PID 有复用可能，匹配时间窗与序列更可靠。
- **验证**：对照冷、温两类 trace 的进程创建、attach、bind、首个 Activity 和呈现段。只计 Application 之后会漏掉前半程。

[闭卷练习 42](../exercises/42-zygote.md) · ← [11 ActivityThread：从进程绑定到 Activity.onCreate](11-activity.md) · [内容目录](../CONTENTS.md) · [43 ATMS 与 WMS：启动成功为什么还没有首帧](43-atms.md) →
