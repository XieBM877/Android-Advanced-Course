# 54 · Compose 编译边界、Layout 与 Lazy 列表

← [31 Hilt 与 AndroidX：Factory 在哪里接手创建](31-hilt.md) · [内容目录](../CONTENTS.md) · [55 Navigation 3、WindowManager 与多窗口](55-nav3.md) →

> **本课目标**：从组合位置追到复用身份、测量和滚动偏移。在仓库根目录运行 `python3 tools/study.py show 54` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

LazyColumn 顶部插入一行后，为什么某个输入框像是“搬到了别人家”？区分组合身份、滚动位置和测量范围；它们都可能用到 index，却不是同一层东西。

> **源码范围**：Compose Runtime 1.7.5、Foundation 1.7.5、UI 1.7.5。

## 先走调用链

```text
编译后组合入口 → Composer 的位置与变化判断 → LazyListItemProvider 取得 key
measureLazyList → 从可见锚点补足需要的项目 → getAndMeasure → MeasureResult.placeChildren
```

```mermaid
sequenceDiagram
    participant A as 列表
    participant B as ItemProvider
    participant C as 组合
    participant D as 滚动状态
    participant E as 测量
    participant F as 子项
    participant G as 布局
    A->>B: 查当前位置对应的 key
    B->>C: 用身份关联内容
    D->>E: 给出首项和偏移
    E->>F: 补足视口并记录尺寸
    E->>G: 按结果摆放
```

## 对着源码推演

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Composables.kt:33-38`

```kotlin
// 导读：remember 的 key 变化判断在当前位置发生。仅给行内 remember 增加 key 不等于已给列表项提供稳定身份。
inline fun <T> remember(
    key1: Any?,
    crossinline calculation: @DisallowComposableCalls () -> T
): T {
    return currentComposer.cache(currentComposer.changed(key1), calculation)
}
```

**源码 · foundation-android:1.7.5**　`fd!commonMain/androidx/compose/foundation/lazy/LazyListItemProvider.kt:84-91`

```kotlin
// 导读：从位置找 key 以及反查位置分开。附近映射没有某个 key，不能直接推出该商品已经不存在。
override fun getKey(index: Int): Any =
    keyIndexMap.getKey(index) ?: intervalContent.getKey(index)

override fun getContentType(index: Int): Any? = intervalContent.getContentType(index)

override val headerIndexes: List<Int> get() = intervalContent.headerIndexes

override fun getIndex(key: Any): Int = keyIndexMap.getIndex(key)
```

教学写法 `items(rows, key = { it.id }, contentType = { it.kind }) { ... }`。ID 表示哪一项，kind 描述结构是否适合复用。原 `[A,B]` 前插 X 后，位置 1 从 B 变成 A；用稳定业务键可以让可保留状态跟 B，而不是跟位置。离开组合以后是否保留还受状态保存策略影响。

**源码 · foundation-android:1.7.5**　`fd!commonMain/androidx/compose/foundation/lazy/LazyListMeasure.kt:209-215`

```kotlin
// 导读：根据可用空间继续测量，累计主轴尺寸。若每个占位符初始高度都是 0，循环可能远超直觉中的可见项数量。
while (index < itemsCount &&
    (currentMainAxisOffset < maxMainAxis ||
        currentMainAxisOffset <= 0 || // filling beforeContentPadding area
        visibleItems.isEmpty())
) {
    val measuredItem = measuredItemProvider.getAndMeasure(index)
    currentMainAxisOffset += measuredItem.mainAxisSizeWithSpacings
```

**源码 · ui-android:1.7.5**　`ui!commonMain/androidx/compose/ui/node/LayoutNodeLayoutDelegate.kt:424-429`

```kotlin
// 导读：放置子项是另一步。不要为了只变位移的效果每帧重新构造整份列表。
private val layoutChildrenBlock: () -> Unit = {
    clearPlaceOrder()
    forEachChildAlignmentLinesOwner {
        it.alignmentLines.usedDuringParentLayout = false
    }
    innerCoordinator.measureResult.placeChildren()
```

看编译边界时，先在实际构建产物中找组合函数的 Composer 参数和 changed 掩码，再回运行库看读状态的 scope。编译器版本、内联和跳过优化会改变具体形状。本章给出 runtime 证据，不把概念图说成一份编译器反汇编。Java 数据源应产生稳定 ID 与新快照。

### 给 LazyColumn 一个数字反例：同样 600 px，为什么一屏量了 100 行？

**源码 · foundation-android:1.7.5**　`fd!commonMain/androidx/compose/foundation/lazy/LazyListItemProvider.kt:45-54`

```kotlin
// 导读：外层记住 state，同时用更新后的内容建立区间和附近的 key 索引。这个索引处理的是身份查找，不替代主轴空间测量。
val latestContent = rememberUpdatedState(content)
return remember(state) {
    val scope = LazyItemScopeImpl()
    val intervalContentState = derivedStateOf(referentialEqualityPolicy()) {
        LazyListIntervalContent(latestContent.value)
    }
    val itemProviderState = derivedStateOf(referentialEqualityPolicy()) {
        val intervalContent = intervalContentState.value
        val map = NearestRangeKeyIndexMap(state.nearestRange, intervalContent)
        LazyListItemProviderImpl(
```

**源码 · foundation-android:1.7.5**　`fd!commonMain/androidx/compose/foundation/lazy/LazyListMeasure.kt:217-227`

```kotlin
// 导读：测过一项后 index 仍会递增。零高度可能造成额外工作，却不是这条有限列表上的死循环。
if (currentMainAxisOffset <= minOffset && index != itemsCount - 1) {
    // this item is offscreen and will not be visible. advance firstVisibleItemIndex
    currentFirstItemIndex = index + 1
    currentFirstItemScrollOffset -= measuredItem.mainAxisSizeWithSpacings
    remeasureNeeded = true
} else {
    maxCrossAxis = maxOf(maxCrossAxis, measuredItem.crossAxisSize)
    visibleItems.add(measuredItem)
}

index++
```

只看前面 `while` 的向前填充阶段：设 100 项，视口 600 px，从第 0 项开始，初始 offset 为 0，无 padding、间距、额外预取和回滚调整。若每项高 100 px，累计量依次为 100、200、…、600，第 6 项填满后循环就能停。若每项高 0，累计量始终不变，直到 index 达到 100 才停。这个数字仅算本段测量，不等于 100 次网络请求，也不是断言实际布局总共只量 6 次。

把临时占位尺寸改到接近真实比例，再观察测量数、触发加载的项目 ID、最终偏移。使用稳定 key 有助于避免行状态错配，不能解决主轴没有前进的问题；图片缓存命中也不能消除错误测量本身的 CPU 成本。

## 设计模式与取舍

按需测量和身份复用减小常规开销，但错误 key 或零尺寸占位会把优化反转。与第 24 课 viewType 和身份的区别对读。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 身份、结构、位置各负责一个决定。 |
| OCP | 增加行类型用 contentType 表达。 |
| LSP | 相同 key 应代表同一逻辑项。 |
| ISP | 行只接收必要内容与动作。 |
| DIP | 把列表模型与尺寸策略分离。 |
| LoD | 不要把私有缓存范围当业务分页边界。 |

## 易混点与验证

- **稳定 key 与不重组**：能保持身份不代表参数永远不变。
- **可见项与被测项**：预取、额外布局和占位可能扩大后者。
- **验证**：给 B 输入文字后前插 X、交换排序、滚出再回来；记录 key 和组合进入退出，再对比零高度和接近真实高度的占位。

[闭卷练习 54](../exercises/54-compose-layout.md) · ← [31 Hilt 与 AndroidX：Factory 在哪里接手创建](31-hilt.md) · [内容目录](../CONTENTS.md) · [55 Navigation 3、WindowManager 与多窗口](55-nav3.md) →
