# 56 · Room migration：升级成功如何证明没有丢数据

← [28 WorkManager：持久任务为何不是定时器](28-work.md) · [内容目录](../CONTENTS.md) · [57 RemoteMediator：网络页与本地事实怎样一致](57-mediator.md) →

> **本课目标**：验证路径选择、结构检查、历史数据和回退风险。在仓库根目录运行 `python3 tools/study.py show 56` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

QA 升级后 Room 打开成功，用户却发现收藏全部消失。数据库有两套验收：结构是否符合新 schema，以及历史数据的业务含义是否保持。前者通过绝不推出后者。

> **源码范围**：Room 2.7.2、Room Testing 2.7.2。

## 先走调用链

```text
打开旧库 → 选择 oldVersion 到 newVersion 的路径 → 依次 migrate → 验证结构 → 更新身份
没有路径 → 按配置决定拒绝打开或破坏性重建
测试 → 创建历史库并写边界数据 → 运行迁移与验证 → 查询业务不变量
```

```mermaid
sequenceDiagram
    participant A as 历史库
    participant B as 路径选择
    participant C as 迁移器
    participant D as 结构验证
    participant E as 业务断言
    A->>B: 版本 1 到 3
    B->>C: 找到直接或组合路径
    C->>D: 执行迁移后比对
    D-->>E: 结构通过仍要检查值
    E->>A: 核对用户和记录归属
```

## 对着源码推演

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/RoomConnectionManager.kt:206-216`

```kotlin
// 导读：迁移成功之后还有 onValidateSchema；不合法会在更新 identity 前报错。
val migrations = configuration.migrationContainer.findMigrationPath(oldVersion, newVersion)
if (migrations != null) {
    openDelegate.onPreMigrate(connection)
    migrations.forEach { it.migrate(connection) }
    val result = openDelegate.onValidateSchema(connection)
    if (!result.isValid) {
        error("Migration didn't properly handle: ${result.expectedFoundMsg}")
    }
    openDelegate.onPostMigrate(connection)
    updateIdentity(connection)
    migrated = true
```

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/RoomConnectionManager.kt:218-230`

```kotlin
// 导读：缺路径时，严格要求迁移则抛错；允许破坏性策略时才可能删除和重建。不要把明确迁移验证失败解释为自动清库。
if (!migrated) {
    if (configuration.isMigrationRequired(oldVersion, newVersion)) {
        error(
            "A migration from $oldVersion to $newVersion was required but not found. " +
                "Please provide the necessary Migration path via " +
                "RoomDatabase.Builder.addMigration(...) or allow for " +
                "destructive migrations via one of the " +
                "RoomDatabase.Builder.fallbackToDestructiveMigration* functions."
        )
    }
    dropAllTables(connection)
    invokeDestructiveMigrationCallback(connection)
    openDelegate.createAllTables(connection)
```

例：1 版 `favorite(id, name)`，2 版加 `owner`，3 版唯一键变成 `(owner,id)`。给所有旧行默认同一用户可能满足结构却泄露归属。应从稳定的历史映射补齐 owner；无法确定时隔离并要求重新关联，不能把当前登录用户当历史事实。对于可重建的缓存分区，也要先证明不包含待上传草稿。

**源码 · room-testing-android:2.7.2**　`rm!androidMain/androidx/room/testing/MigrationTestHelper.android.kt:273-284`

```kotlin
// 导读：这是 SupportSQLiteDatabase 重载；使用 SQLiteDriver 时应选对应的验证入口。
open fun runMigrationsAndValidate(
    name: String,
    version: Int,
    validateDroppedTables: Boolean,
    vararg migrations: Migration
): SupportSQLiteDatabase {
    check(delegate is SupportSQLiteMigrationTestHelper) {
        "MigrationTestHelper functionality returning a SupportSQLiteDatabase is not possible " +
            "because a SQLiteDriver was provided during configuration."
    }
    return delegate.runMigrationsAndValidate(name, version, validateDroppedTables, migrations)
}
```

验证矩阵至少包含 1→2、2→3、1→3 和空库直建；若另外提供 1→3 直达边，记录实际执行路径。保留历史 schema 及有空值、重复业务 ID、非 ASCII 数据的样本。测试后按用户核对主键集合、列语义、索引约束和待同步记录；只数总行数看不见错配。Kotlin 与 Java Migration 的差别不是事务可靠性保证。

### 从 1 升 4，有路可走却找不到：为什么增加一条 Migration 反而失败？

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/util/MigrationUtil.kt:94-110`

```kotlin
// 导读：升级按目标版本降序枚举，降级按相反方向。只有朝目标前进且不越界的候选才会入选。
var migrationStart = start
while (if (upgrade) migrationStart < end else migrationStart > end) {
    // Use ordered keys and start searching from one end of them.
    val (targetNodes, keySet) =
        if (upgrade) {
            getSortedDescendingNodes(migrationStart)
        } else {
            getSortedNodes(migrationStart)
        } ?: return null
    var found = false
    for (targetVersion in keySet) {
        val shouldAddToPath =
            if (upgrade) {
                targetVersion in (migrationStart + 1)..end
            } else {
                targetVersion in end until migrationStart
            }
```

**源码 · room-runtime-android:2.7.2**　`room!commonMain/androidx/room/util/MigrationUtil.kt:111-124`

```kotlin
// 导读：命中后立刻推进 migrationStart 并 break；后面无合适候选返回 null。这里没有保存一条可回去重试的分支栈。
        if (shouldAddToPath) {
            // We are iterating over the key set of targetNodes, so we can assume it
            // won't return a null value.
            result.add(targetNodes[targetVersion]!!)
            migrationStart = targetVersion
            found = true
            break
        }
    }
    if (!found) {
        return null
    }
}
return result
```

先只注册 `1→2、2→4`，可到达 4。再增加 `1→3` 但没有 `3→4`。从 1 到 4 时先枚举较大的 3，走到 3 后没有出口，返回 null；即使图上仍有 `1→2→4`，这个实现也不保证回溯。**图论上存在路径**与**目标版本的选择算法能走完**不是一回事。

```mermaid
flowchart LR
    V1[版本 1] -->|先选较大的目标| V3[版本 3]
    V3 --> X[无后继，选择失败]
    V1 -.->|存在但不回溯| V2[版本 2]
    V2 --> V4[版本 4]
```

修复可以补全 3→4 的正确转换，或重新组织直达边。还应断言每个历史版本真正执行过哪些迁移，且用旧库数据核验结果。直接启用 destructive fallback 可能只是把路径缺口变成静默数据丢失。

## 设计模式与取舍

Migration 把版本变化变成显式步骤；结构验收是后置条件，业务断言补足语义。快速重建的成本可能是不可恢复的数据损失。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 结构迁移与账号归属判断分开。 |
| OCP | 新增版本补迁移边与历史样本。 |
| LSP | 不同可达路径应产生一致业务结果。 |
| ISP | 缓存和用户原始数据用不同销毁策略。 |
| DIP | 测试依赖历史 schema 而非当前实体臆造旧库。 |
| LoD | 不要让 UI 在打开失败时直接删文件。 |

## 易混点与验证

- **崩溃消失与修复**：删除后能开库不代表修复了生产数据。
- **应用回退与 DB 降级**：旧 APK 未必能读升级后的 schema，回滚需要版本兼容方案。
- **验证**：使用临时测试数据库执行 migration helper，保留写入前后的按用户快照与错误分类，禁止拿真实用户库做破坏性对照。

[闭卷练习 56](../exercises/56-migration.md) · ← [28 WorkManager：持久任务为何不是定时器](28-work.md) · [内容目录](../CONTENTS.md) · [57 RemoteMediator：网络页与本地事实怎样一致](57-mediator.md) →
