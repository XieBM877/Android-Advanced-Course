# 43 · ATMS 与 WMS：启动成功为什么还没有首帧

← [42 Zygote、AMS、进程绑定：冷启动到底冷在哪](42-zygote.md) · [内容目录](../CONTENTS.md) · [12 ViewRootImpl：从 requestLayout 到一帧](12-view-root.md) →

> **本课目标**：区分任务、进程、窗口和可见结果。在仓库根目录运行 `python3 tools/study.py show 43` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

`startActivity()` 没抛异常，为什么屏幕还没出现？服务端决定启动、客户端创建 Activity、窗口获得资格和第一帧呈现，是四个不同的承诺。

> **源码范围**：Android 17 QPR2 · frameworks/base。

## 先走调用链

```text
调用端 → ATMS 任务与启动决策 → ActivityTaskSupervisor.startSpecificActivity → realStartActivityLocked
system_server → ClientLifecycleManager.scheduleTransactionItems ⇢ 应用主线程执行事务
需要可见窗口时：应用 WindowManager → Session → WMS.addWindow → 后续 relayout 和图形提交
```

```mermaid
sequenceDiagram
    participant A as 请求方
    participant B as ATMS
    participant C as 进程记录
    participant D as 应用主线程
    participant E as WMS
    participant F as 合成端
    A->>B: 请求启动
    B->>C: 有没有活的应用线程
    B->>D: 提交启动事务
    D->>E: 通过 Session 申请窗口
    E-->>D: 校验后返回窗口结果
    D->>F: 绘制并提交后才可能呈现
```

## 对着源码推演

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1198-1208`

```java
// 导读：有进程记录还要有可用线程。远端在检查后仍可能死亡，RemoteException 不能靠前面的判断消除。
void startSpecificActivity(ActivityRecord r, boolean andResume, boolean checkConfig) {
    // Is this activity's application already running?
    final WindowProcessController wpc =
            mService.getProcessController(r.processName, r.getUid());

    boolean knownToBeDead = false;
    if (wpc != null && wpc.hasThread()) {
        try {
            realStartActivityLocked(r, wpc, andResume, checkConfig);
            return;
        } catch (RemoteException e) {
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1249-1251`

```java
// 导读：需要进程时异步请求创建，回接第 42 课。不要把这里理解成在锁里等整个首帧。
mService.startProcessAsync(r, knownToBeDead, isTop,
        isTop ? HostingRecord.HOSTING_TYPE_TOP_ACTIVITY
                : HostingRecord.HOSTING_TYPE_ACTIVITY);
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1106-1111`

```java
// 导读：调度的是 launch 与目标生命周期项目，成功布尔值描述安排结果，并非像素已上屏。
final boolean isSuccessful = mService.getLifecycleManager().scheduleTransactionItems(
        proc.getThread(),
        // Immediately dispatch the transaction, so that if it fails, the server can
        // restart the process and retry now.
        true /* shouldDispatchImmediately */,
        launchActivityItem, lifecycleItem);
```

ATMS 关注任务、Activity 记录和生命周期协调。WMS 关注窗口、令牌、布局与显示归属；它们共同协作，并不意味着每个 Manager 都是独立 Linux 进程。已有实例复用、启动模式、转场和不可见启动都可能改变路径。

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/WindowManagerService.java:1783-1786`

```java
// 导读：重复加入同一客户端窗口被单独拒绝，别把所有 add 异常都叫 token 过期。
if (mWindowMap.containsKey(client.asBinder())) {
    ProtoLog.w(WM_ERROR, "Window %s is already added", client);
    return errorAddWindowResult(WindowManagerGlobal.ADD_DUPLICATE_ADD);
}
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/WindowManagerService.java:1835-1839`

```java
// 导读：token 缺失还要看窗口类型与创建资格。不是所有窗口都可以随意补造令牌。
if (token == null) {
    if (!unprivilegedAppCanCreateTokenWith(parentWindow, callingUid, type,
            rootType, attrs.token, attrs.packageName)) {
        return errorAddWindowResult(WindowManagerGlobal.ADD_BAD_APP_TOKEN);
    }
```

典型事故是异步结果捕获了上一轮 Activity，旋转后用旧宿主显示对话框。Java 匿名类和 Kotlin lambda 都可能保留旧对象；把调用切回主线程只修线程，不修 owner。维护由当前活跃宿主消费的展示状态，避免检查与真正显示之间再次跨异步边界。

### 有应用线程却仍然请求启动进程：检查与使用之间发生了什么？

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1209-1218`

```java
// 导读：正常调用返回就退出这段路径。若 IPC 抛出 RemoteException，记录疑似已死并清掉旧的名称和 PID 映射，而不是继续向同一个旧句柄发请求。
    Slog.w(TAG, "Exception when starting activity "
            + r.intent.getComponent().flattenToShortString(), e);
}

// If a dead object exception was thrown -- fall through to
// restart the application.
knownToBeDead = true;
// Remove the process record so it won't be considered as alive.
mService.mProcessNames.remove(wpc.mName, wpc.mUid);
mService.mProcessMap.remove(wpc.getPid());
```

**源码 · android17-qpr2-release @ 008444ab4b0b**　`base!services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1219-1226`

```java
// 导读：另一个分支处理无宿主的 SDK sandbox Activity，明确中止。这是“没有宿主就一定拉新进程”的反例。
} else if (ActivityTaskManagerService.isSdkSandboxActivityIntent(
        mService.mContext, r.intent)) {
    Slog.e(TAG, "Abort sandbox activity launching as no sandbox process to host it.");
    r.finishIfPossible("No sandbox process for the activity", false /* oomAdj */);
    r.launchFailed = true;
    r.detachFromProcess();
    return;
}
```

把 `hasThread()` 当作某一时刻的观察，不是给下一步事务的存活担保。可复用路径可能在拿到记录后、事务送达前失去对端。此时既能看到一次复用尝试，也能看到随后冷启动的工作。只按用户点击次数对日志分组，会误判成重复点击或重复创建 UI。

验证时记录目标进程身份、异常、是否走到 startProcessAsync、随后是否真正 attach，再接 WMS.addWindow。一个旧 PID 的错误与新 PID 的首帧可以属于同一次用户意图。别把远端死亡、窗口 token 无效与前置绘制被取消统称为白屏。

## 设计模式与取舍

系统用事务命令协调生命周期，用 token 将请求限定到窗口所有者。解耦管理和显示允许异步启动，却要求用不同里程碑观测成功。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 任务选择与窗口合法性分层。 |
| OCP | 新增显示策略不应侵入业务页面。 |
| LSP | 替代宿主必须满足窗口生命周期契约。 |
| ISP | 页面传展示意图而非直接暴露 WindowSession。 |
| DIP | 对话框协调器依赖当前 owner。 |
| LoD | 别跨层查系统窗口表找可用 token。 |

## 易混点与验证

- **Activity token 与用户会话**：前者用于框架身份，不是业务登录凭证。
- **onResume 与实际呈现**：合成端仍可能未收到可显示的新 buffer。
- **验证**：旋转后人为延后一次展示结果，同时记录旧新宿主、窗口添加结果与 FrameTimeline，区分宿主失效、重复添加、纯绘制慢。

[闭卷练习 43](../exercises/43-atms.md) · ← [42 Zygote、AMS、进程绑定：冷启动到底冷在哪](42-zygote.md) · [内容目录](../CONTENTS.md) · [12 ViewRootImpl：从 requestLayout 到一帧](12-view-root.md) →
