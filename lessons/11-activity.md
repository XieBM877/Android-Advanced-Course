# 11 · ActivityThread：从进程绑定到 Activity.onCreate

← [44 Binder native 与驱动：请求怎样等到 reply](44-binder-driver.md) · [内容目录](../CONTENTS.md) · [42 Zygote、AMS、进程绑定：冷启动到底冷在哪](42-zygote.md) →

> **本课目标**：区分冷启动、事务投递、实例创建和生命周期回调。在仓库根目录运行 `python3 tools/study.py show 11` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

冷启动时谁先执行：Application、Provider，还是 Activity？要先区分“对象已经构造”和“onCreate 已经返回”。本课从应用进程已建立、接到绑定请求开始，不把进程创建和页面创建揉成一步。

> **源码范围**：Android SDK 35 rev 1。

## 先走调用链

```text
普通冷启动：主线程 H.BIND_APPLICATION → handleBindApplication → makeApplicationInner → installContentProviders → callApplicationOnCreate
启动事务：ApplicationThread.scheduleTransaction → ClientTransactionHandler.scheduleTransaction ⇢ H.EXECUTE_TRANSACTION
主线程：TransactionExecutor → LaunchActivityItem.execute → handleLaunchActivity → performLaunchActivity → Instrumentation.callActivityOnCreate → Activity.performCreate → onCreate
```

```mermaid
sequenceDiagram
    participant A as 系统
    participant B as 应用主线程
    participant C as Provider
    participant D as Application
    participant E as Activity
    A->>B: 绑定应用
    B->>C: 安装并调用 onCreate
    B->>D: 调用 onCreate
    A->>B: 投递启动事务
    B->>E: attach 后调用 onCreate
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:7480-7484`

```java
// 导读：正常模式且列表非空时才安装这些 Provider；restricted backup 是明确例外。
if (!data.restrictedBackupMode) {
    if (!ArrayUtils.isEmpty(data.providers)) {
        installContentProviders(app, data.providers);
    }
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:7496-7499`

```java
// 导读：Application 实例先前已经创建，这里才正式调用生命周期方法。
try {
    timestampApplicationOnCreateNs = SystemClock.elapsedRealtimeNanos();
    mInstrumentation.callApplicationOnCreate(app);
} catch (Exception e) {
```

若自动初始化的 Provider 在 `onCreate` 读取你打算在 Application.onCreate 才赋的 `lateinit`，顺序就反了。构造阶段和 `attachBaseContext` 也不是合适的 Activity UI 初始化时机。另一个进程有自己的 Application 与静态字段，不能假设“整个安装包只执行一次”。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ClientTransactionHandler.java:54-57`

```java
// 导读：先 preExecute，再发消息。收到系统请求的调用栈与实际执行事务的主线程栈不是一条。
void scheduleTransaction(ClientTransaction transaction) {
    transaction.preExecute(this);
    sendMessage(ActivityThread.H.EXECUTE_TRANSACTION, transaction);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:2629-2635`

```java
// 导读：H 从 Message 取出事务，交给 TransactionExecutor；不能在本版本只搜索旧的 LAUNCH_ACTIVITY 消息。
case EXECUTE_TRANSACTION:
    final ClientTransaction transaction = (ClientTransaction) msg.obj;
    final ClientTransactionListenerController controller =
            ClientTransactionListenerController.getInstance();
    controller.onClientTransactionStarted();
    try {
        mTransactionExecutor.execute(transaction);
```

`TransactionExecutor` 执行事务项。`LaunchActivityItem.java:112` 把记录交给 `handleLaunchActivity`，`ActivityThread.java:4234` 进入 `performLaunchActivity`。这里通过 Instrumentation 实例化 Activity、准备 Context、attach，然后才调用下面代码。Java 构造函数或 Kotlin `init` 均早于 attach，此时不要依赖窗口与 Intent 已就绪。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:4025-4032`

```java
// 导读：普通与可持久化路径使用不同重载。返回后 mCalled 用于检测 super 调用。
r.activity = activity;
if (r.isPersistable()) {
    mInstrumentation.callActivityOnCreate(activity, r.state, r.persistentState);
} else {
    mInstrumentation.callActivityOnCreate(activity, r.state);
}
if (!activity.mCalled) {
    throw new SuperNotCalledException(
```

`Instrumentation.java:1526` 再调用 `performCreate`。创建不是恢复焦点，更不是首帧显示。复用既有进程不需要重新走整套 Application 绑定；复用 Activity 实例时还可能走 onNewIntent，不是必定创建。

### 构造函数、attach 和 onCreate 之间，到底装配了什么？

假设深链传入 `itemId=7`。先比较同一个 Activity 对象在三个断点能依赖的状态，而不是只记先后顺序。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:3940-3944`

```java
// 导读：先通过 Instrumentation 创建实例。把 intent 交给工厂，并不等于业务构造函数里已完成 Activity.attach。
activity = mInstrumentation.newActivity(
        cl, component.getClassName(), r.intent);
StrictMode.incrementExpectedActivityCount(activity.getClass());
r.intent.setExtrasClassLoader(cl);
r.intent.prepareToEnterProcess(isProtectedComponent(r.activityInfo),
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/ActivityThread.java:3997-4005`

```java
// 导读：实例产生以后才把上下文、窗口令牌、Application、Intent 和旧配置记录等接到实例上，定制 Intent 也可能在这里替换。
activityBaseContext.setOuterContext(activity);
activity.attach(activityBaseContext, this, getInstrumentation(), r.token,
        r.ident, app, r.intent, r.activityInfo, title, r.parent,
        r.embeddedID, r.lastNonConfigurationInstances, config,
        r.referrer, r.voiceInteractor, window, r.activityConfigCallback,
        r.assistToken, r.shareableActivityToken, r.initialCallerInfoAccessToken);

if (customIntent != null) {
    activity.mIntent = customIntent;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/app/Instrumentation.java:1524-1528`

```java
// 导读：普通 Bundle 路径在前后处理之间调用 performCreate，这与手动调用 onCreate 不是同一回事。
public void callActivityOnCreate(Activity activity, Bundle icicle) {
    prePerformCreate(activity);
    activity.performCreate(icicle);
    postPerformCreate(activity);
}
```

在 Kotlin `val id = intent.getIntExtra(...)` 中，属性初始化随构造发生；移动到 onCreate 才进入已装配的生命周期。写成 `by lazy` 只把风险变成“首次读取发生在哪”：若又在 init 里读它，问题仍在。Java 字段初始化器有同样时序。

排障时先看栈顶是 `newActivity` 里的业务构造、`attach`，还是 `callActivityOnCreate` 内部。如果已经进了 onCreate，回到框架才抛 `SuperNotCalledException`，要查覆写路径是否提前 return，不能把这几类崩溃都归为系统启动失败。

## 设计模式与取舍

ClientTransaction 与事务项具有 Command 角色，Instrumentation 是创建和回调的中介，Activity 的生命周期钩子具有 Template Method 特征。调度顺序由框架控制，不是业务主动调用 onCreate。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 实例创建、状态推进、内容渲染各自分离。 |
| OCP | 覆写生命周期钩子，而非替换事务循环。 |
| LSP | 保留父类 onCreate 必需行为。 |
| ISP | 初始化器只取必要 Context，不索取 Activity 全部能力。 |
| DIP | 将初始化依赖显式传入，而非赌全局字段已赋值。 |
| LoD | 业务不访问 ActivityThread 内部事务表。 |

## 易混点与验证

- **冷启动与重建**：旋转通常重建 Activity，不一定重建进程；进程恢复要另看第 20 课。
- **onCreate 与首帧**：内容准备好不表示已经 measure，更不表示屏幕已呈现。
- **验证（设备）**：在调试包的 Provider、Application、Activity 构造、onCreate、首个帧回调打印 PID 与 uptime。比较首次进入、旋转和返回前台，不把帧回调当像素呈现证明。

[闭卷练习 11](../exercises/11-activity.md) · ← [44 Binder native 与驱动：请求怎样等到 reply](44-binder-driver.md) · [内容目录](../CONTENTS.md) · [42 Zygote、AMS、进程绑定：冷启动到底冷在哪](42-zygote.md) →
