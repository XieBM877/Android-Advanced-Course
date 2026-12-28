# 30 · Compose：LaunchedEffect 为什么又发请求

← [29 Compose：改了数据为什么没有重组](29-compose-state.md) · [内容目录](../CONTENTS.md) · [31 Hilt 与 AndroidX：Factory 在哪里接手创建](31-hilt.md) →

> **本课目标**：沿组合身份、key 与遗忘回调管理副作用。在仓库根目录运行 `python3 tools/study.py show 30` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

`LaunchedEffect(Unit)` 为什么返回页面又请求了一次？它的“一次”是**同一组合身份留在组合中的这一段时间**，不是整个进程一次，也不是整个 ViewModel 一次。

> **源码范围**：Compose Runtime 1.7.5。

## 先走调用链

```text
组合：LaunchedEffect(key) → remember(key) → Composer.cache(changed(key), ...)
成功应用：LaunchedEffectImpl.onRemembered → scope.launch；离开或换 key → 旧实例 onForgotten → cancel
外部订阅：DisposableEffectImpl.onRemembered → 注册并存清理器；onForgotten → dispose
```

```mermaid
sequenceDiagram
    participant A as 组合
    participant B as Effect
    participant C as 旧任务
    participant D as 新任务
    A->>B: 记住 key A 并启动任务
    A->>B: 同位置同 key 复用
    A->>B: 切换 key 时遗忘旧实例
    B->>C: 请求取消
    A->>D: 按新 key 启动
```

## 对着源码推演

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Effects.kt:336-341`

```kotlin
// 导读：当前 applyContext 提供任务上下文，remember 管这个 effect 实例。
    key1: Any?,
    block: suspend CoroutineScope.() -> Unit
) {
    val applyContext = currentComposer.applyCoroutineContext
    remember(key1) { LaunchedEffectImpl(applyContext, block) }
}
```

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Composables.kt:32-38`

```kotlin
// 导读：key 参与是否重新计算，但同一位置和组合身份仍是前提。
@Composable
inline fun <T> remember(
    key1: Any?,
    crossinline calculation: @DisallowComposableCalls () -> T
): T {
    return currentComposer.cache(currentComposer.changed(key1), calculation)
}
```

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Effects.kt:288-297`

```kotlin
// 导读：进入后才启动任务，离开时取消的是这份实例持有的 Job，不是所有由其间接触发的工作。
override fun onRemembered() {
    // This should never happen but is left here for safety
    job?.cancel("Old job was still running!")
    job = scope.launch(block = task)
}

override fun onForgotten() {
    job?.cancel(LeftCompositionCancellationException())
    job = null
}
```

手推：组合 key=7 → 启动 J1；同位置只改主题，仍 7 → 不因 key 重启；切为 8 → 取消 J1、启动 J2；条件分支移除页面 → 取消 J2；再进同样的 8 → 新 J3。取消是协作式的，旧任务清理和新任务执行可能交叠。若调用 `vm.refresh()` 后它另在 viewModelScope 中 launch，effect 的 Job 结束并不自动取消那次加载。

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/SnapshotState.kt:309-312`

```kotlin
// 导读：rememberUpdatedState 保留容器并写入新值，长期任务在使用时读取最新回调。
@Composable
fun <T> rememberUpdatedState(newValue: T): State<T> = remember {
    mutableStateOf(newValue)
}.apply { value = newValue }
```

教学示例：

```kotlin
val onTimeoutNow by rememberUpdatedState(onTimeout)
LaunchedEffect(itemId) {
    delay(1_000)       // itemId 改变应重新计时；仅替换回调不必重计时
    onTimeoutNow()     // 在真正触发时读当前的回调
}
```

不要为了少重启把请求参数全藏到 rememberUpdatedState。若数据源已切换，就应该重建订阅。列表中位置会漂移时先提供稳定 item key，再判断 effect key。

### 注册到底发生在 remember 计算里，还是提交之后？

**源码 · runtime-android:1.7.5**　`cmp!commonMain/androidx/compose/runtime/Effects.kt:82-93`

```kotlin
// 导读：DisposableEffect 的清理句柄由 onRemembered 产生。若还没有被记住就被放弃，onAbandoned 没有同一份已安装监听要释放。
override fun onRemembered() {
    onDispose = InternalDisposableEffectScope.effect()
}

override fun onForgotten() {
    onDispose?.dispose()
    onDispose = null
}

override fun onAbandoned() {
    // Nothing to do as [onRemembered] was not called.
}
```

假设要监听播放器 P，调用方可能只换回调，也可能真换播放器。正确边界是资源身份决定重订阅，回调值在事件发生时读取。

```kotlin
// 教学示意：addListener/removeListener 必须使用同一个 listener 对象。
val currentOnStatus by rememberUpdatedState(onStatus)
DisposableEffect(player) {
    val listener = StatusListener { status -> currentOnStatus(status) }
    player.addListener(listener)
    onDispose { player.removeListener(listener) }
}
```

同一个 player 只换回调，不应拆订阅；P1 切成 P2，应从 P1 注销后由新实例监听 P2。若改成固定 Unit，组合位置保留时就会继续听旧播放器。如果把 addListener 移到 composable 函数体里，某次计算被放弃时未必有配对的 dispose，这就是不能把组合计算当成已经提交的原因。

## 设计模式与取舍

RememberObserver 提供生命周期钩子，DisposableEffect 体现成对获取和释放资源的做法。把寿命绑定在组合上很直观，但不等价于 Android STARTED 门槛。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 组合声明 UI，effect 管外部工作。 |
| OCP | 通过 key 定义重建策略，避免函数体直接发请求。 |
| LSP | 替换任务须能正确响应取消并释放资源。 |
| ISP | 回调变化和资源变化分开表达。 |
| DIP | 把加载器做成可替换依赖，测试可控时间。 |
| LoD | 组件不直接取消 ViewModel 的全部任务。 |

## 易混点与验证

- **离开组合与 ON_STOP**：UI 仍在组合而宿主已停止是可能的；可见性收集看第 19 课。
- **点击与进入**：用户点击才启动的工作用事件回调与合适 scope，不要靠每次重组执行副作用。
- **验证（设备）**：记录每个 key 的开始、finally 和 listener 注册数。分别更换 lambda、更换 itemId、移除再插回分支，确认没有多份订阅。

[闭卷练习 30](../exercises/30-compose-effects.md) · ← [29 Compose：改了数据为什么没有重组](29-compose-state.md) · [内容目录](../CONTENTS.md) · [31 Hilt 与 AndroidX：Factory 在哪里接手创建](31-hilt.md) →
