# 64 · 资深实战：为跨进程离线搜索做架构评审

← [32 列表页：慢请求、旋转、重试与过期响应](32-feed.md) · [内容目录](../CONTENTS.md) · [返回入口](../README.md)

> **本课目标**：用并发协议、故障注入、性能预算、灰度和回滚闭环。在仓库根目录运行 `python3 tools/study.py show 64` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

现在你是负责上线的人。两个页面和后台任务同时刷新同一账号，切换账号时旧请求还在飞；数据库正在升级，服务端有时已提交但丢失回复。评审时不要先选库，先写下谁有权提交、重启后凭什么恢复、出了问题如何停。

> **源码范围**：Android SDK 35 rev 1、Room 2.7.2、WorkManager 2.9.1。各机制提供局部保证，不构成一个跨系统事务。

## 先走调用链

```text
业务入口 → 按账号和查询确定分区 → 短事务登记代次与必要的持久意图
前台协程或后台工作 → 事务外访问网络 → 回事务核对会话、代次和游标 → 原子提交
订阅端 → 按当前分区读取 → 生命周期门控 → 显示；监控端 → 分层验收或停止放量
```

```mermaid
sequenceDiagram
    participant A as UI
    participant B as 数据库
    participant C as 服务端
    participant D as 后台任务
    participant E as 用户
    participant F as 当前页面
    A->>B: 登记会话和查询版本
    A->>C: 读请求带本次标识
    D->>C: 写操作带稳定幂等键
    E->>B: 切换账号并更新会话纪元
    C-->>B: 通过仓库尝试提交旧结果
    B->>B: 条件不符，拒绝旧结果
    B-->>F: 只展示当前会话数据
```

## 对着源码推演

### 1. 先写三条不可妥协的规则

1. 当前账号不显示上一账号的记录。相同账号退出又登入也产生新的 session epoch；进程内变量归零不能使旧工作重新合法。
2. 一次查询的新鲜度由共享分区内的提交规则决定，不由最后返回的网络包决定。行与下一游标一起提交，旧错误也不能清掉新 loading。
3. 对外写入采用可重试投递与服务端幂等，不承诺客户端单方面做到跨系统 exactly-once。读请求的 revision 可以变化，写操作重试的 operationId 必须稳定。

### 2. 给三种并发边界找证据

**源码 · Android SDK Sources · API 35 rev 1**　`a!java/util/concurrent/ConcurrentHashMap.java:1131-1140`

```java
// 导读：进程内的条件更新会比较当前值。把清理限定在自己发布的对象上，避免删掉新一轮的 in-flight。
V ev = e.val;
if (cv == null || cv == ev ||
    (ev != null && cv.equals(ev))) {
    oldVal = ev;
    if (value != null)
        e.val = value;
    else if (pred != null)
        pred.next = e.next;
    else
        setTabAt(tab, i, e.next);
```

这是单进程加速，不是跨进程锁。若值的 equals 把两个不同任务视为相等，条件删除也可能误中。使用具备唯一身份的令牌或对象。第 34 课的单飞只能省调用，不能用作数据库的提交授权。

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/util/DBUtil.kt:56-62`

```kotlin
// 导读：Room 在事务边界之后安排失效；业务的会话与版本校验仍需自己放进同一写事务。
if (!isReadOnly && !transactor.inTransaction()) {
    invalidationTracker.sync()
}
val result = transactor.withTransaction(type) { block.invoke(this) }
if (!isReadOnly && !transactor.inTransaction()) {
    invalidationTracker.refreshAsync()
}
```

教学伪 SQL，使用参数绑定，`accepted_rev` 表示本业务已接受的最近刷新代次。只为“一代一次刷新”设计，分页追加还应检查前置游标或独立页版本。

```sql
UPDATE feed_head SET accepted_rev = :rev, cursor = :next
 WHERE account = :account AND partition_key = :part
   AND session_epoch = :epoch AND requested_rev = :rev
   AND accepted_rev < :rev;
-- 检查受影响行数恰好为 1，才在同一事务内更新该分区的记录。
-- 若后续写入失败，整个事务回滚。初始 accepted_rev 应为非空的约定起点。
```

前提是该行唯一、会话切换事务确实使旧行失效、所有写者遵守同一协议。读者也必须按会话或已授权分区过滤，不能单靠写者拒绝旧包。跨进程观察还要核对失效通知机制；数据库提交正确不意味着另一个进程的内存缓存已经刷新。

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/WorkerWrapper.java:487-495`

```java
// 导读：这里的事务决定的是本地本轮运行资格。它和上面的业务事务、服务端事务是三套不同边界。
mWorkDatabase.beginTransaction();
try {
    WorkInfo.State currentState = mWorkSpecDao.getState(mWorkSpecId);
    if (currentState == ENQUEUED) {
        mWorkSpecDao.setState(RUNNING, mWorkSpecId);
        mWorkSpecDao.incrementWorkSpecRunAttemptCount(mWorkSpecId);
        mWorkSpecDao.setStopReason(mWorkSpecId, WorkInfo.STOP_REASON_NOT_STOPPED);
        setToRunning = true;
    }
```

### 3. 如何避免落库成功却没有任务？

业务改变与待发送记录在**同一业务库事务**里落盘，operationId 唯一。提交后再触发 WorkManager 排空，应用启动或定期修复未确认记录。不能声称业务库与 WorkManager 自己的数据库天然共用一个事务。若“业务提交后、入队前”进程终止，要靠下一次扫描投递。若“远端成功后、本地确认前”终止，重试复用同一 operationId，由服务端返回既有结果。权限已失效的旧操作不可借用新账号身份上传。

| 故障注入点 | 必须保持 | 怎么看出来 |
|---|---|---|
| 两端同时刷同一分区 | 只接受当前版本 | 受影响行数、旧响应拒绝计数 |
| 写入一半终止 | 行与游标同进退 | 重开库检查主键和游标 |
| 切换账号后旧 200 到达 | 无越权展示或上传 | 按会话测试查询和写入均被隔离 |
| 提交后未入队 | 下轮能找回待办 | outbox 最老年龄与补扫记录 |
| 远端成功后丢确认 | 业务只有一次结果 | 服务端按 ID 查记录、客户端确认状态 |
| 升级后回滚 | 旧版本仍可读取或明确禁止危险降级 | 历史 schema 回放与最低兼容版本 |

### 4. 让面试官看见你的决策依据

**备选 A**：只用内存 StateFlow，交付快，不能保证恢复和跨进程一致；临时提示可以用，草稿不能用。**备选 B**：全部串在一个大锁里，模型简单却可能把 UI 和数据库锁绑到慢网络上。**选择 C**：短事务、请求在外、提交做条件校验，接受失败重试与补扫复杂度。若项目确认只有单页面、纯读、无离线需求，则退回更简单的内存版本，不为了展示架构堆组件。

上线先以受控测试和匿名指标建立基线，再在兼容数据格式下小范围试用。预先约定分设备的首屏、首交互、错误率、过期拒绝、待办积压与耗电预算。账号串数据等正确性问题出现即停止放量；性能回退先关闭新调度路径并保留待办，不通过清库“回滚”。先扩展 schema、兼容新旧读写，再渐进迁移，最后才移除旧字段。

### 不要把三个“唯一”互相替代：给同一场故障安排四个判据

上面伪 SQL 的 `accepted_rev < :rev` 只解决一次刷新的一份提交。它**不适用于同代连续 APPEND**。分页的前置条件应加入“数据库当前 cursor 仍等于本次请求所依据的 cursor”，并在内容与游标一起提交的事务内做条件更新。首次游标可能为 null；SQL 的 `= NULL` 不能表达“两边均为空”，要用符合具体数据库语义的空值比较或单独的首次刷新分支。

| 层次 | 身份示例 | 允许什么 / 拒绝什么 |
|---|---|---|
| 同进程单飞 | 会话 5、查询 X、刷新 43 | 合并相同在途读取；新进程有自己的表 |
| 业务库条件提交 | 会话 5、分区 X、代次 43、前置 C1 | 允许 C1→C2；另一个持 C1 的迟到响应不能再推进 |
| 后台唯一工作 | 待办扫描器名称 | 限制本地重复调度，不证明某个业务写已经确认 |
| 服务端操作号 | 租户范围内的稳定 operationId | 同一业务重放返回已确认结果；同号不同载荷应拒绝或报告冲突 |

**源码 · work-runtime:2.9.1**　`work!androidx/work/impl/utils/EnqueueRunnable.java:266-271`

```java
// 导读：这是 KEEP 在本版同名工作检查中的提前返回分支；已有 ENQUEUED 或 RUNNING 工作时，新的调度请求可能根本没有产生新任务。
if (existingWorkPolicy == KEEP) {
    for (WorkSpec.IdAndState idAndState : existingWorkSpecIdAndStates) {
        if (idAndState.state == ENQUEUED || idAndState.state == RUNNING) {
            return false;
        }
    }
```

**剩余窗口**：扫描器最后一次查库为空 → 新事务写入待办 → 新的 KEEP 调度看见旧任务还在 RUNNING，未新增 → 旧扫描器退出。待办没有丢，但可能一直等。仅在循环末尾再查一次只能缩小窗口，不能消除跨数据库交接。用独立的持久补扫机会、最老待办年龄告警和授权检查保证可恢复性；若系统一直不给执行机会，不承诺固定时限。

[SQLite 实验](../labs/feed_store.py) 可复现“过期游标被拒”和“同业务号不同内容冲突”两项。KEEP 时间窗是基于本段源码的交错推演，需要在实际 WorkManager 测试环境再验证。

## 设计模式与取舍

这是 Repository、事务式 outbox、条件提交与幂等消费者的组合建议，不是任何单个库的默认保证。关键是明确每个机制能证明什么和不能证明什么。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分清 UI、协调、存储提交与远端去重责任。 |
| OCP | 新增同步触发源仍复用一套提交规则。 |
| LSP | 前台和后台替代执行时维持相同授权与幂等约定。 |
| ISP | 按查询、提交、确认分别暴露最小接口。 |
| DIP | 注入时钟、网络和可控持久层以做故障注入。 |
| LoD | 界面不向下穿透去取消全局请求或删除内部表。 |

## 易混点与验证

- **去重与幂等**：本地合并减少次数，幂等处理重复到达时的结果；不能互相替代。
- **降级与数据回退**：关功能开关不代表数据库字段或已发送操作可以逆转。
- **验证**：先跑 [SQLite 故障实验](../labs/README.md)，再把相同输入带入真实 Room 多进程、WorkManager 和服务端测试。前者只验证条件更新、回滚和重放模型，不证明跨设备行为。

[闭卷练习 64](../exercises/64-senior.md) · ← [32 列表页：慢请求、旋转、重试与过期响应](32-feed.md) · [内容目录](../CONTENTS.md) · [返回入口](../README.md)
