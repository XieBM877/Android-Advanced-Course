# 25 · Room：一次写入怎样让查询 Flow 更新

← [53 View Binding 与 Data Binding：生成代码与重新绑定](53-binding.md) · [内容目录](../CONTENTS.md) · [26 DataStore：两个并发加一为什么能变成二](26-datastore.md) →

> **本课目标**：追踪事务提交、失效通知与重新查询。在仓库根目录运行 `python3 tools/study.py show 25` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

只修改一行不符合 WHERE 条件的数据，为什么列表查询仍执行了？Room 的可观察查询先收到“相关表可能变了”，再重新跑 SQL。它没有直接收到一个已经算好的行级 diff。

> **源码范围**：Room 2.7.2。运行库入口不是业务项目生成的 DAO 实现。

## 先走调用链

```text
收集侧：生成的 DAO 调用 FlowBuilder.createFlow → InvalidationTracker.createFlow → conflate → performSuspending 执行查询
写入侧：internalPerform → 必要时 sync → 外层写事务 → refreshAsync ⇢ 检查失效表 → 增加版本
读侧：相关表版本变化 → 上游发射 → map 再查询 → 下游接收新结果
```

```mermaid
sequenceDiagram
    participant A as 收集端
    participant B as 失效跟踪器
    participant C as 查询器
    participant D as 写入端
    participant E as 数据库
    A->>B: 首次订阅
    B->>C: 初始查询
    D->>E: 事务提交
    E->>B: 相关表变化
    B->>C: 重新执行 SQL
    C-->>A: 返回新快照
```

## 对着源码推演

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/coroutines/FlowBuilder.kt:31-39`

```kotlin
// 导读：这是给生成代码用的一条运行时路径。首个信号来自 emitInitialState，map 的内容才是真正查询。
fun <R> createFlow(
    db: RoomDatabase,
    inTransaction: Boolean,
    tableNames: Array<String>,
    block: (SQLiteConnection) -> R
): Flow<R> =
    db.invalidationTracker.createFlow(*tableNames, emitInitialState = true).conflate().map {
        performSuspending(db, true, inTransaction, block)
    }
```

教学 DAO 声明（不是生成源码）：

```kotlin
@Query("SELECT * FROM item WHERE ownerId = :id ORDER BY updated DESC")
fun observeItems(id: Long): Flow<List<Item>>
```

观察 ownerId=7。首次收集就要加载当前行，不等写入发生。ownerId=9 更新的也是 `item` 表，足以触发失效；SQL 重新过滤后结果可能仍是原列表。对查询结果使用 `distinctUntilChanged()` 可能减少下游渲染，却不自动省掉上游已执行的 SQL。

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/util/DBUtil.kt:56-63`

```kotlin
// 导读：此事务路径下，非只读、当前不在外层事务是关键。嵌套写不能把中间状态直接作为最终结果发布。
if (!isReadOnly && !transactor.inTransaction()) {
    invalidationTracker.sync()
}
val result = transactor.withTransaction(type) { block.invoke(this) }
if (!isReadOnly && !transactor.inTransaction()) {
    invalidationTracker.refreshAsync()
}
result
```

`sync()` 在这里是同步失效跟踪所需的机制，不是把远端数据同步到本机。事务正常返回后才继续到此处的 refresh。事务抛错回滚不能据此推导已经提交；只读调用也不应自己引发无限刷新。

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/InvalidationTracker.kt:428-432`

```kotlin
// 导读：确认存在失效表后增加表版本，通知内容仍不是新行对象。
if (invalidatedTableIds.isNotEmpty()) {
    observedTableVersions.increment(invalidatedTableIds)
    onInvalidatedTablesIds.invoke(invalidatedTableIds)
}
return invalidatedTableIds
```

把连续三次写入和一次慢查询放在时间线上，`conflate` 允许合并待处理通知；不要以发射次数做收费记账。这里选取 Room 2.7.2 的一条 runtime 路径，Java DAO 返回 LiveData、其他 driver 或旧版生成器可走不同入口；具体项目先从生成的 DAO 实现反查，不要在接口里找实现体。

### 失效表名是怎样从一组版本数字里算出来的？

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/InvalidationTracker.kt:236-253`

```kotlin
// 导读：首轮没有旧版本向量，走初始信号分支；以后只比较订阅集合涉及的表下标，再把新的版本向量留作下轮基准。
var currentVersions: IntArray? = null
observedTableVersions.collect { newVersions ->
    if (currentVersions == null) {
        // Initial invalidation of all tables, to kick-start the flow
        if (emitInitialState) {
            emit(resolvedTableNames.toSet())
        }
    } else {
        val invalidatedTablesNames =
            resolvedTableNames.filterIndexed { i, _ ->
                checkNotNull(currentVersions)[tableIds[i]] !=
                    newVersions[tableIds[i]]
            }
        if (invalidatedTablesNames.isNotEmpty()) {
            emit(invalidatedTablesNames.toSet())
        }
    }
    currentVersions = newVersions
```

假定观察 `item` 和 `tag`，为方便演示把版本数组顺序写成 `[item,tag,log]`。以下是假设收集端确实看到了每次版本变化的推演，不是通知频率承诺。

| 前后向量 | 这条订阅收到什么 | 原因 |
|---|---|---|
| 无 → `[2,5,0]` | 初始两表 | 上游要求 emitInitialState |
| `[2,5,0]` → `[2,5,1]` | 不发 | log 不在本次 tableIds 中 |
| `[2,5,1]` → `[3,5,1]` | item | 即使只改了其他用户的行，也要重查 |
| `[3,5,1]` → `[4,6,1]` | item 与 tag 的集合 | 一次重查即可读取新的关联结果 |

这也解释了为什么观察两张表的 JOIN 与 UI 分别收集两次再拼接不是同一语义。后者的两个读操作可能位于不同提交之后；要的是同一时刻的关联视图时，应从 SQL 和事务边界保证，而不是只调整 Flow 合并算子。

## 设计模式与取舍

DAO 隔离查询契约，InvalidationTracker 体现 Observer。以表为粒度简化依赖跟踪，换来一些无关重查。优化前先量 SQL 次数与单次成本。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 查询定义、事务和 UI 映射分开。 |
| OCP | 增加查询可新增 DAO 方法，不修改跟踪器。 |
| LSP | 替代实现需保持初始发射、排序和事务可见性。 |
| ISP | 只读列表只拿观察接口，不暴露全表删除。 |
| DIP | 仓库依赖 DAO 契约，不依赖生成类名。 |
| LoD | UI 不直接管理 SQLite 连接与失效表。 |

## 易混点与验证

- **事务与通知次数**：一致性边界不等于观察者逐写回放，不能用 Flow 重建操作日志。
- **可观察查询与永久缓存**：冷查询再次收集可重新执行；共享要另选 owner 和启动策略。
- **验证（设备）**：调试库打开查询回调，分别改同表另一用户、当前用户和无关表；统计 SQL、Flow、render 三处次数。先保证事务提交并等待异步通知。

[闭卷练习 25](../exercises/25-room.md) · ← [53 View Binding 与 Data Binding：生成代码与重新绑定](53-binding.md) · [内容目录](../CONTENTS.md) · [26 DataStore：两个并发加一为什么能变成二](26-datastore.md) →
