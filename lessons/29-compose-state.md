# 29 · Compose：改了数据为什么没有重组

← [58 WorkManager 链：依赖失败、约束与重复执行](58-work-chain.md) · [内容目录](../CONTENTS.md) · [30 Compose：LaunchedEffect 为什么又发请求](30-compose-effects.md) →

> **本课目标**：读快照策略、读取依赖与重组调度。在仓库根目录运行 `python3 tools/study.py show 29` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

`mutableStateOf(mutableListOf())` 里 add 了元素，屏幕为什么不动？先分清 Compose 追踪的对象：读的是哪个 State、写有没有经过它的 setter、读发生在哪个阶段。

> **源码范围**：Compose Runtime 1.7.5。

## 先走调用链

```text
组合时：读取 State.value → Snapshot 读取观察 → Composition.recordReadOf → 关联当前 RecomposeScope
写入：SnapshotMutableStateImpl.value= → policy.equivalent → 写入状态记录 → 快照变更可见并通知
组合读者：记录依赖变更 → 作用域失效 → Recomposer.performRecompose → 需要时 applyChanges
```

```mermaid
sequenceDiagram
    participant A as 组合
    participant B as 状态
    participant C as 依赖表
    participant D as 写者
    participant E as 重组器
    A->>B: 读取快照值
    A->>C: 记录读取范围
    D->>B: 写入非等价值
    B->>E: 通知依赖变化
    E->>A: 重新计算并按需应用
```

## 对着源码推演

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/SnapshotState.kt:58-61`

```kotlin
// 导读：默认策略按结构相等比较。它管写入等价性，不负责监听任意内部对象。
fun <T> mutableStateOf(
    value: T,
    policy: SnapshotMutationPolicy<T> = structuralEqualityPolicy()
): MutableState<T> = createSnapshotMutableState(value, policy)
```

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/SnapshotState.kt:134-139`

```kotlin
// 导读：getter 读当前快照可见的记录，setter 向策略提问；只有不等价才走改写路径。
override var value: T
    get() = next.readable(this).value
    set(value) = next.withCurrent {
        if (!policy.equivalent(it.value, value)) {
            next.overwritable(this, it) { this.value = value }
        }
```

教学对照（Kotlin）：

```kotlin
// 分成两个独立的 Composable 观察，避免正确组的更新顺带重组错误组。
@Composable fun MutableRows() {
    val wrong = remember { mutableStateOf(mutableListOf<String>()) }
    val count = wrong.value.size
    Button(onClick = { wrong.value.add("A") }) { Text("$count") }
}

@Composable fun SnapshotRows() {
    var rows by remember { mutableStateOf(listOf<String>()) }
    val count = rows.size
    Button(onClick = { rows = rows + "A" }) { Text("$count") }
}
```

点击第一组只修改普通列表，没有经过 State 的 setter；第二组在点击时创建不同的列表并写回。另一种选择是支持快照观察的 `mutableStateListOf`，但列表元素内部的普通可变字段仍不自动获得追踪。

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Composition.kt:891-899`

```kotlin
// 导读：组合读取时把状态对象与当前可重组作用域关联；不是给整个 Activity 挂一个重画监听。
composer.currentRecomposeScope?.let {
    it.used = true
    val alreadyRead = it.recordRead(value)
    if (!alreadyRead) {
        if (value is StateObjectImpl) {
            value.recordReadIn(ReaderKind.Composition)
        }

        observations.add(value, it)
```

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Composition.kt:918-924`

```kotlin
// 导读：顺着依赖表找读过该值的 scope。IMMINENT 是一种特定结果，不能把这里当成每次写入的唯一直接调用栈。
private fun invalidateScopeOfLocked(value: Any) {
    // Invalidate any recompose scopes that read this value.
    observations.forEachScopeOf(value) { scope ->
        if (scope.invalidateForResult(value) == InvalidationResult.IMMINENT) {
            // If we process this during recordWriteOf, ignore it when recording modifications
            observationsProcessed.add(value, scope)
        }
```

`Recomposer.kt:615–619,684–686` 展示重组计算与应用变更分开的过程。写入、快照应用、安排重组、实际绘制不保证一一对应。若在布局或绘制阶段才读取状态，可触发相应阶段更新而不必走同样的组合依赖。Java 模型即使改了 getter 返回值，也要经 Compose 能观察的桥梁发布。

### 状态改变、重组计算、提交变更，为什么是三个断点？

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Recomposer.kt:613-620`

```kotlin
// 导读：这里迭代的是待处理 composition，performRecompose 的非空结果才被加入待应用集合。不能把一次写入等同于一个 apply。
while (toRecompose.isNotEmpty() || toInsert.isNotEmpty()) {
    try {
        toRecompose.fastForEach { composition ->
            performRecompose(composition, modifiedValues)?.let {
                toApply += it
            }
            alreadyComposed.add(composition)
        }
```

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Recomposer.kt:681-686`

```kotlin
// 导读：对待提交集合执行 applyChanges。它把组合变更应用到目标，但不是显示系统的呈现回执。
toApply.fastForEach { composition ->
    toComplete.add(composition)
}
toApply.fastForEach { composition ->
    composition.applyChanges()
}
```

教学对照：同一份列表，标题读取数量，图标只读取选中颜色。若在父级先读取整个大对象，再把多个派生值下传，读取依赖会记在父级对应 scope；若仅在图标内部读取独立的颜色 State，失效起点就能不同。不能据此保证整棵子树一定跳过，因为参数变化、编译器生成的稳定性判断和其他依赖仍然参与。

排查“数字不动”时先检查写入是否经过 setter 且不等价，再找谁在组合时读取了它，最后检查是否产生了可应用变化。排查“画面掉帧”则还要沿布局、绘制和渲染跟出去。把每次函数体中的 println 当作用户看见的帧数会混淆三层。

## 设计模式与取舍

快照提供版本化状态，观察关系定位变化范围，MutationPolicy 是 Strategy。细粒度订阅可减少无关计算，代价是必须识别真实读取位置与相等语义。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分离状态保存、读取跟踪、调度与渲染。 |
| OCP | 通过策略扩展等价判断，避免滥用强制刷新。 |
| LSP | 自定义等价关系必须符合业务可观察差异。 |
| ISP | 展示组件尽量收不可变值和事件回调。 |
| DIP | 让组件依赖 UI state，不直接查询数据库。 |
| LoD | 子组件只读自己需要的片段，不遍历全局可变模型。 |

## 易混点与验证

- **remember 与可观察**：前者记住某个位置的对象，本身不让内部字段可观察。
- **重组与重绘**：组合、布局、绘制是不同阶段；观察到屏幕变化也可能是别的状态触发顺便读到了旧修改。
- **验证（设备）**：在成功组合后的 SideEffect 记录次数，对比普通可变列表、不可变替换和 SnapshotStateList。保持其他输入稳定，避免用日志状态本身触发新重组。

[闭卷练习 29](../exercises/29-compose-state.md) · ← [58 WorkManager 链：依赖失败、约束与重复执行](58-work-chain.md) · [内容目录](../CONTENTS.md) · [30 Compose：LaunchedEffect 为什么又发请求](30-compose-effects.md) →
