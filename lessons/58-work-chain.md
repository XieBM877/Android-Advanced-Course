# 58 · WorkManager 链：依赖失败、约束与重复执行

← [57 RemoteMediator：网络页与本地事实怎样一致](57-mediator.md) · [内容目录](../CONTENTS.md) · [29 Compose：改了数据为什么没有重组](29-compose-state.md) →

> **本课目标**：推演多前驱汇合、重试、取消和持久化验收。在仓库根目录运行 `python3 tools/study.py show 58` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

图片上传任务前面是压缩和获取授权，两者可以并行。压缩成功了，上传为什么还不运行？WorkManager 的依赖是一个持久化汇合点，不是任一前驱完成就通知下一个。

> **源码范围**：WorkManager 2.9.1。

## 先走调用链

```text
EnqueueRunnable → 遍历 prerequisites → FAILED、CANCELLED、BLOCKED 或可入队
WorkerWrapper 成功事务 → 查 dependent → 所有前驱已成功才改为 ENQUEUED
scheduler 再判约束 → 获取执行资格 → 成功、退避重试或终止
```

```mermaid
sequenceDiagram
    participant A as 压缩
    participant B as 依赖表
    participant C as 授权
    participant D as 上传
    participant E as 调度器
    A->>B: 成功
    C->>B: 需要重试
    B->>D: 仍 BLOCKED
    C->>B: 重试成功
    B->>D: 改为 ENQUEUED
    E->>D: 网络满足后才有执行机会
```

## 对着源码推演

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/utils/EnqueueRunnable.java:297-304`

```java
// 导读：这是入队时已观察到前驱状态的判定。失败优先于取消，否则未全部成功时等待。
if (hasPrerequisite && !hasCompletedAllPrerequisites) {
    if (hasFailedPrerequisites) {
        workSpec.state = FAILED;
    } else if (hasCancelledPrerequisites) {
        workSpec.state = CANCELLED;
    } else {
        workSpec.state = BLOCKED;
    }
```

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/WorkerWrapper.java:583-590`

```java
// 导读：成功路径只推进仍 BLOCKED 且全部前置成功的任务。ENQUEUED 后仍有调度条件。
for (String dependentWorkId : dependentWorkIds) {
    if (mWorkSpecDao.getState(dependentWorkId) == BLOCKED
            && mDependencyDao.hasCompletedAllPrerequisites(dependentWorkId)) {
        Logger.get().info(TAG,
                "Setting status to enqueued for " + dependentWorkId);
        mWorkSpecDao.setState(ENQUEUED, dependentWorkId);
        mWorkSpecDao.setLastEnqueueTime(dependentWorkId, currentTimeMillis);
    }
```

假设 A 压缩已成功、B 获取授权正在 backoff，C 上传不能消费一半的输入。B 若永久失败，盲目创建相同依赖链可能重复失败；若授权会过期，应该把有效性检查放在接近提交的时刻，而不是假设一次成功永久可用。把草稿 ID 和内容版本作为稳定输入，避免把大文件、临时凭证或 Activity 放进 Data。

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/WorkerWrapper.java:538-542`

```java
// 导读：Retry 将前驱放回可重新调度的状态。与前驱 FAILED 是两种不同的依赖结果。
mWorkSpecDao.setState(ENQUEUED, mWorkSpecId);
mWorkSpecDao.setLastEnqueueTime(mWorkSpecId, mClock.currentTimeMillis());
mWorkSpecDao.resetWorkSpecNextScheduleTimeOverride(mWorkSpecId,
        mWorkSpec.getNextScheduleTimeOverrideGeneration());
mWorkSpecDao.markWorkSpecScheduled(mWorkSpecId, SCHEDULE_NOT_REQUESTED_YET);
```

测试清单：控制初始延迟、网络约束和 scheduler，向 Worker 注入假仓库，显式模拟 B 失败一次再成功、C 提交后丢确认和整条链取消。Java Worker 和 CoroutineWorker 都要在实际业务完成后报告结果。唯一工作策略还需明确 KEEP、替换或追加的产品语义；本地唯一名不是服务器幂等键。

### 为什么给失败链继续 APPEND，新任务也可能从未执行？

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/utils/EnqueueRunnable.java:232-244`

```java
// 导读：这里找的是没有后继的叶子，把它们当成新工作的前置条件；不是简单在时间序列尾部加一个任务。
if (existingWorkPolicy == APPEND || existingWorkPolicy == APPEND_OR_REPLACE) {
    DependencyDao dependencyDao = workDatabase.dependencyDao();
    List<String> newPrerequisiteIds = new ArrayList<>();
    for (WorkSpec.IdAndState idAndState : existingWorkSpecIdAndStates) {
        if (!dependencyDao.hasDependents(idAndState.id)) {
            hasCompletedAllPrerequisites &= (idAndState.state == SUCCEEDED);
            if (idAndState.state == FAILED) {
                hasFailedPrerequisites = true;
            } else if (idAndState.state == CANCELLED) {
                hasCancelledPrerequisites = true;
            }
            newPrerequisiteIds.add(idAndState.id);
        }
```

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/utils/EnqueueRunnable.java:246-259`

```java
// 导读：APPEND_OR_REPLACE 若碰到失败或取消的前置，进入删除旧命名工作记录、清空候选依赖的路径。是否允许丢掉这段关系要由业务判断。
if (existingWorkPolicy == APPEND_OR_REPLACE) {
    if (hasCancelledPrerequisites || hasFailedPrerequisites) {
        // Delete all WorkSpecs with this name
        WorkSpecDao workSpecDao = workDatabase.workSpecDao();
        List<WorkSpec.IdAndState> idAndStates =
                workSpecDao.getWorkSpecIdAndStatesForName(name);
        for (WorkSpec.IdAndState idAndState : idAndStates) {
            workSpecDao.delete(idAndState.id);
        }
        // Treat this as a new chain of work.
        newPrerequisiteIds = Collections.emptyList();
        hasCancelledPrerequisites = false;
        hasFailedPrerequisites = false;
    }
```

举例：同名的导出链 `压缩 → 上传`，上传永久失败。此时用户重新触发导出：APPEND 把失败的上传当作前驱，后继可以直接继承失败；APPEND_OR_REPLACE 在上述条件下允许从新链开始。若旧链还正常等待，这个策略仍可能选择追加，不能把名字中的 REPLACE 理解为无条件替换。

如果旧失败原因是用户撤销授权，换策略也不能用新账号凭据继续执行旧操作。关键业务记录与错误原因应留在业务库，不能仅靠可被删除的调度记录作为审计依据。测试至少覆盖旧链进行中、已经失败和已经取消三种起点。

## 设计模式与取舍

持久 DAG 表达依赖与汇合。它让进程回收后仍有恢复依据，代价是要处理过期输入和重放。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 依赖条件与执行约束独立。 |
| OCP | 新增校验步骤需要定义失败传播。 |
| LSP | 成功必须代表产物确实可用。 |
| ISP | 下游只拿产物 ID 和版本。 |
| DIP | 用可控依赖测试状态变换。 |
| LoD | Worker 不靠查页面栈判断取消。 |

## 易混点与验证

- **BLOCKED 与 ENQUEUED**：前者可能缺依赖，后者仍会因约束等待。
- **调度测试与幂等测试**：TestDriver 能控制触发条件，不能证明远端永不重复写。
- **验证**：记录每个 WorkSpec 的 ID、依赖、尝试次数和状态，分别撤销网络和取消前驱，对照不同结果。

[闭卷练习 58](../exercises/58-work-chain.md) · ← [57 RemoteMediator：网络页与本地事实怎样一致](57-mediator.md) · [内容目录](../CONTENTS.md) · [29 Compose：改了数据为什么没有重组](29-compose-state.md) →
