# 23 · Navigation：同一目的地为何有两个 ViewModel

← [22 Fragment 与 Activity Result：页面还在，View 怎么没了](22-fragment.md) · [内容目录](../CONTENTS.md) · [24 RecyclerView：复用的到底是什么](24-recycler.md) →

> **本课目标**：按 back stack entry 判断复用、弹栈与保存。在仓库根目录运行 `python3 tools/study.py show 23` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

用户连续打开两个不同商品详情，都是 `detail`，为什么各有一份 ViewModel？destination 是页面定义，entry 是一次进栈记录。第 20 课的 store 属于谁，才是关键。

> **源码范围**：Navigation 2.8.9。本课是 Navigation 2，Navigation 3 的另一套模型见 55。

## 先走调用链

```text
NavController.navigate → 按选项先尝试恢复 → 尝试 launchSingleTopInternal → 否则创建 NavBackStackEntry
entry.viewModelStore → ViewModelStoreProvider.getViewModelStore(entry.id) → Provider 查 key
pop → popEntryFromBackStack → 保存或销毁 → 条件满足时清该 id 的 store
```

```mermaid
sequenceDiagram
    participant A as 用户
    participant B as 导航器
    participant C as 记录甲
    participant D as 记录乙
    A->>B: 第一次打开详情
    B->>C: 创建独立 entry
    A->>B: 再次打开详情
    B->>D: 同目的地可创建新 entry
    A->>B: 返回
    B->>D: 根据保存和转场决定清理
```

## 对着源码推演

**源码 · navigation-runtime:2.8.9**　`nav!androidx/navigation/NavController.kt:2029-2038`

```kotlin
// 导读：restore 与 singleTop 都是条件分支，不是普通 navigate 的默认同义词。
if (navOptions?.shouldRestoreState() == true && backStackMap.containsKey(node.id)) {
    navigated = restoreStateInternal(node.id, finalArgs, navOptions, navigatorExtras)
} else {
    launchSingleTop =
        navOptions?.shouldLaunchSingleTop() == true && launchSingleTopInternal(node, args)

    if (!launchSingleTop) {
        // Not a single top operation, so we're looking to add the node to the back stack
        val backStackEntry =
            NavBackStackEntry.create(
```

把栈自底向上写成 `[Home#h, Detail(7)#a, Detail(8)#b]`。两个 Detail 可以共享 destination 定义，却是不同的访问。若希望两个步骤共同编辑一份资料，明确选择共同导航图的 entry 作 owner，而不是把所有状态提到 Activity。用 destination ID 查 entry 时还要确认拿到的是哪一次匹配。

**源码 · navigation-common:2.8.9**　`nc!androidx/navigation/NavBackStackEntry.kt:215-223`

```kotlin
// 导读：这里传的是 entry 自身 id，并检查它没有销毁且宿主提供了 store 支持。
check(lifecycle.currentState != Lifecycle.State.DESTROYED) {
    "You cannot access the NavBackStackEntry's ViewModels after the " +
        "NavBackStackEntry is destroyed."
}
checkNotNull(viewModelStoreProvider) {
    "You must call setViewModelStore() on your NavHostController before " +
        "accessing the ViewModelStore of a navigation graph."
}
return viewModelStoreProvider.getViewModelStore(id)
```

**源码 · navigation-runtime:2.8.9**　`nav!androidx/navigation/NavController.kt:814-830`

```kotlin
// 导读：保存状态与过渡中是两个单独的条件。不能从“调用了 pop”直接推断 onCleared 已执行。
if (entry.lifecycle.currentState.isAtLeast(Lifecycle.State.CREATED)) {
    if (saveState) {
        // Move the state through STOPPED
        entry.maxLifecycle = Lifecycle.State.CREATED
        // Then save the state of the NavBackStackEntry
        savedState.addFirst(NavBackStackEntryState(entry))
    }
    if (!transitioning) {
        entry.maxLifecycle = Lifecycle.State.DESTROYED
        unlinkChildFromParent(entry)
    } else {
        entry.maxLifecycle = Lifecycle.State.CREATED
    }
}
if (!saveState && !transitioning) {
    viewModel?.clear(entry.id)
}
```

若普通 pop 顶部 b、不保存、无未完成转场，b 的 store 可清除，a 重新成为可见页面。若要切换多标签页，saveState 和后续 restoreState 需正确配对且有可恢复记录；保留状态会占用资源。进程死亡后恢复的是可重建信息，不是原 VM Java 对象。Kotlin DSL 和 Java NavOptions.Builder 最终都得看这些选项值。

### launchSingleTop 换了参数，会不会换 ViewModel？

**源码 · navigation-runtime:2.8.9**　`nav!androidx/navigation/NavController.kt:2072-2078`

```kotlin
// 导读：图节点要核对整段子层级；普通目的地则核对当前栈顶的 destination ID。不能只查参数相同或历史里出现过。
    if (backQueue.size - nodeIndex != childHierarchyId.size) return false
    val backQueueId = backQueue.subList(nodeIndex, backQueue.size).map { it.destination.id }
    // then make sure the backstack and singleTop stack is exact match
    if (backQueueId != childHierarchyId) return false
} else if (node.id != currentBackStackEntry?.destination?.id) {
    return false
}
```

**源码 · navigation-runtime:2.8.9**　`nav!androidx/navigation/NavController.kt:2082-2087`

```kotlin
// 导读：成功路径可构造新的 entry 包装对象并交给后续流程。不要只靠 entry 引用变化判断逻辑状态已重建。
while (backQueue.lastIndex >= nodeIndex) {
    val oldEntry = backQueue.removeLastKt()
    unlinkChildFromParent(oldEntry)
    val newEntry = NavBackStackEntry(oldEntry, oldEntry.destination.addInDefaultArgs(args))
    tempBackQueue.addFirst(newEntry)
}
```

**源码 · navigation-common:2.8.9**　`nc!androidx/navigation/NavBackStackEntry.kt:80-91`

```kotlin
// 导读：构造器接收新的 arguments，却沿用了旧 entry.id 与 store provider。回到前文的 getViewModelStore(id) 看实际身份。
constructor(
    entry: NavBackStackEntry,
    arguments: Bundle? = entry.arguments
) : this(
    entry.context,
    entry.destination,
    arguments,
    entry.hostLifecycleState,
    entry.viewModelStoreProvider,
    entry.id,
    entry.savedState
) {
```

假设栈顶是同一个普通 Detail 目的地，参数为 7；再次导航到 Detail(8)，本次未走 restore、未弹出 owner，且 singleTop 判断成功。外壳可变、参数可变，`store + VM key + 类型` 却可能全部未变。若 V1 只在 init 里读取一次商品 7，切到 8 后还显示 7，并不能证明 Router 没收到参数。更换业务查询时显式传新 ID 或重新定义 owner，而不是期望工厂再做一次初始化。

反例：栈是 `[Home, Detail(7), Cart]`，此刻目标不是栈顶，不能按上面的路径假定复用。这是 Navigation 2.8.9 的实现，不外推到第 55 课的 Navigation 3。

## 设计模式与取舍

NavController 组织导航，Navigator 处理具体目的地，entry 相当于带状态的访问记录。栈可以表达历史，但也会把对象的寿命延长到离屏以后。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 目的地描述、访问记录与页面状态分离。 |
| OCP | 通过 Navigator 扩展新的目的地处理方式。 |
| LSP | 替换导航实现时必须保留返回和恢复语义。 |
| ISP | 子页面只需动作回调，不需要全部 NavController 权限。 |
| DIP | 业务发出导航意图，由宿主决定如何实现。 |
| LoD | 避免子页面硬编码跨多层栈的下标。 |

## 易混点与验证

- **singleTop 与全栈去重**：它只解决符合条件的栈顶行为，不是在任意深度按业务 ID 找唯一对象。
- **popUpTo 与 inclusive**：是否连目标一起弹出会直接影响该 owner 的存活。
- **验证（设备）**：用不同参数连续进同一目的地，记录 entry.id、VM 标识、转场结束和 onCleared。分别切换保存选项，等动画完成再比较。

[闭卷练习 23](../exercises/23-navigation.md) · ← [22 Fragment 与 Activity Result：页面还在，View 怎么没了](22-fragment.md) · [内容目录](../CONTENTS.md) · [24 RecyclerView：复用的到底是什么](24-recycler.md) →
