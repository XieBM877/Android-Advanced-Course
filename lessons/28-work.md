# 28 · WorkManager：持久任务为何不是定时器

← [27 Paging 3：刷新为什么不是加载下一页](27-paging.md) · [内容目录](../CONTENTS.md) · [56 Room migration：升级成功如何证明没有丢数据](56-migration.md) →

> **本课目标**：追踪入库、调度、抢占执行资格和退避。在仓库根目录运行 `python3 tools/study.py show 28` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

用户离开页面后仍要同步草稿，为什么不直接 `launch`？协程的 owner 消失，内存里的待办也会消失。WorkManager 保存工作描述并在条件允许时调度，不承诺某秒准时执行，更不保证外部副作用恰好一次。

> **源码范围**：WorkManager 2.9.1。

## 先走调用链

```text
调用方：WorkManager.enqueue → WorkContinuationImpl → EnqueueRunnable.run → WorkDatabase 事务 → Schedulers.schedule
调度入口 ⇢ Processor → WorkerWrapper → trySetRunning → ListenableWorker.startWork → 异步结果
一次性任务：成功或失败进入相应终态；Retry → rescheduleAndResolve → ENQUEUED 等待再调度
```

```mermaid
sequenceDiagram
    participant A as 调用方
    participant B as 工作库
    participant C as 调度器
    participant D as Worker
    A->>B: 提交工作图
    B->>C: 提供符合条件的工作
    C->>B: 事务检查执行资格
    C->>D: 开始工作
    D-->>B: 重试时回到待调度
```

## 对着源码推演

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/utils/EnqueueRunnable.java:89-97`

```java
// 导读：入库后判断是否需要安排调度。这里的 Operation.SUCCESS 说的是入队操作，不是上传成功。
boolean needsScheduling = addToDatabase();
if (needsScheduling) {
    // Enable RescheduleReceiver, only when there are Worker's that need scheduling.
    final Context context =
            mWorkContinuation.getWorkManagerImpl().getApplicationContext();
    PackageManagerHelper.setComponentEnabled(context, RescheduleReceiver.class, true);
    scheduleWorkInBackground();
}
mOperation.markState(Operation.SUCCESS);
```

`addToDatabase` 在 `EnqueueRunnable.java:116–129` 处理 continuation 及事务。工作可能因依赖而 BLOCKED，也可能尚未满足网络、电量等约束。不同 scheduler 提供执行机会，不应该各自对外多做一次同样的业务。

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/WorkerWrapper.java:485-496`

```java
// 导读：在数据库事务里检查 ENQUEUED，再写 RUNNING 并记尝试次数。观察到调度信号不等于取得执行资格。
private boolean trySetRunning() {
    boolean setToRunning = false;
    mWorkDatabase.beginTransaction();
    try {
        WorkInfo.State currentState = mWorkSpecDao.getState(mWorkSpecId);
        if (currentState == ENQUEUED) {
            mWorkSpecDao.setState(RUNNING, mWorkSpecId);
            mWorkSpecDao.incrementWorkSpecRunAttemptCount(mWorkSpecId);
            mWorkSpecDao.setStopReason(mWorkSpecId, WorkInfo.STOP_REASON_NOT_STOPPED);
            setToRunning = true;
        }
        mWorkDatabase.setTransactionSuccessful();
```

假定两条调度路径几乎同时到达，后来的检查已看见 RUNNING 就不能再靠这段推进。但若服务器已收到草稿、进程却在写本地成功状态前退出，未来可再次尝试。这个事务覆盖的是本地状态，不覆盖远端服务器。

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/WorkerWrapper.java:468-473`

```java
// 导读：返回 Retry 进入重新安排路径，不要自己在 worker 里无限 sleep。
} else if (result instanceof ListenableWorker.Result.Retry) {
    Logger.get().info(
            TAG,
            "Worker result RETRY for " + mWorkDescription);
    rescheduleAndResolve();
} else {
```

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/WorkerWrapper.java:535-543`

```java
// 导读：重新设置 ENQUEUED、记录时间并清理调度标记，等待后续按照退避与约束计算机会。
private void rescheduleAndResolve() {
    mWorkDatabase.beginTransaction();
    try {
        mWorkSpecDao.setState(ENQUEUED, mWorkSpecId);
        mWorkSpecDao.setLastEnqueueTime(mWorkSpecId, mClock.currentTimeMillis());
        mWorkSpecDao.resetWorkSpecNextScheduleTimeOverride(mWorkSpecId,
                mWorkSpec.getNextScheduleTimeOverrideGeneration());
        mWorkSpecDao.markWorkSpecScheduled(mWorkSpecId, SCHEDULE_NOT_REQUESTED_YET);
        mWorkDatabase.setTransactionSuccessful();
```

Java `Worker.doWork()` 是同步工作入口，`ListenableWorker.startWork` 有自己的调用和 Future 契约；Kotlin `CoroutineWorker` 可挂起且要配合取消。不要启动无主协程后就 return success。区分临时网络错误、需要用户修复的永久输入错误、任务被停止；周期工作和上面的一次性终态不同。

### Retry 要等多久：用尝试次数算一遍

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/model/WorkSpec.kt:503-511`

```kotlin
// 导读：这里只看一次性工作、处于退避状态、没有周期覆盖的分支。线性与指数使用的倍数不同，最终还受最大延迟限制。
} else if (isBackedOff) {
    val isLinearBackoff = backoffPolicy == BackoffPolicy.LINEAR
    val delay =
        if (isLinearBackoff) backoffDelayDuration * runAttemptCount else Math.scalb(
            backoffDelayDuration.toFloat(),
            runAttemptCount - 1
        )
            .toLong()
    lastEnqueueTime + delay.coerceAtMost(WorkRequest.MAX_BACKOFF_MILLIS)
```

设基数 30 秒，第一次运行时尝试计数已增加为 1。每次都返回 Retry，不考虑上限、额外约束和调度延迟。表中写的是**从这一次重新入队的时间算起**，不是从第一次创建任务起累计的时刻。

| 本轮尝试次数 | 线性等待 | 指数等待 |
|---:|---:|---:|
| 1 | 30 秒 | 30 秒 |
| 2 | 60 秒 | 60 秒 |
| 3 | 90 秒 | 120 秒 |
| 4 | 120 秒 | 240 秒 |

如果第 3 次失败在 10:00 重新入队，指数策略最早约 10:02 再尝试；10:02 网络不满足，仍不会因此强行运行。只观察前两次失败无法区分两种策略。永久参数错误若也一律 retry，只会留下积压；明确哪些错误可恢复，给用户可见的修复出口。

## 设计模式与取舍

WorkRequest 可视为持久化 Command；调度器是可选策略，工作依赖组成图。持久化提升恢复能力，同时需要重试、版本兼容、幂等和观测。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 入库、安排时机、执行和幂等处理独立。 |
| OCP | 增加 Worker 类可扩展任务类型。 |
| LSP | 替换 Worker 时仍须在真正完成后报告结果。 |
| ISP | 输入只放必要 ID，不传整张图片。 |
| DIP | 通过 WorkerFactory 或仓库注入执行依赖。 |
| LoD | Worker 从持久存储取任务，不寻找旧页面实例。 |

## 易混点与验证

- **唯一工作与幂等**：unique work 策略协调本地同名任务，不替远端消除重复副作用。
- **最早时间与准点**：退避、系统调度与约束都可推迟执行。进程被回收和用户强行停止应用也不能混为一谈。
- **验证（测试环境）**：用测试 driver 控制约束，第一次返回 retry、第二次 success，观察 WorkInfo 与外部提交 ID；不要依赖睡眠固定分钟数的测试。

[闭卷练习 28](../exercises/28-work.md) · ← [27 Paging 3：刷新为什么不是加载下一页](27-paging.md) · [内容目录](../CONTENTS.md) · [56 Room migration：升级成功如何证明没有丢数据](56-migration.md) →
