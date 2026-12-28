# 20 · ViewModel 与 SavedStateHandle：旋转和杀进程差在哪

← [19 LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](19-lifecycle.md) · [内容目录](../CONTENTS.md) · [21 LiveData：连续 postValue 为什么少通知一次](21-live-data.md) →

> **本课目标**：用 owner、store、key、恢复快照解释身份。在仓库根目录运行 `python3 tools/study.py show 20` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

旋转后 ViewModel 的字段还在，进程被回收后却只有搜索词恢复了。先问两个独立问题：**能否找到同一个内存对象？能否用保存的数据重建新对象？**

> **源码范围**：Activity 1.9.3、ViewModel 2.8.7、ViewModel SavedState 2.8.7。

## 先走调用链

```text
Activity：ensureViewModelStore → 取回 nonConfigurationInstances 的 store 或新建
Provider.get → getViewModel → store[key] + 类型检查 → 命中返回，否则 Factory.create → put
新建且需要保存状态时：CreationExtras → createSavedStateHandle → 按 key 取已恢复状态与默认参数
```

```mermaid
sequenceDiagram
    participant A as 页面
    participant B as Provider
    participant C as Store
    participant D as Factory
    participant E as 新页面
    A->>B: 按 key 请求 ViewModel
    B->>C: 查兼容实例
    B->>D: 未命中才创建
    D-->>C: 经 Provider 存入实例
    E->>C: 配置变化可接管原 store
```

## 对着源码推演

**源码 · activity:1.9.3**　`ac!androidx/activity/ComponentActivity.kt:551-560`

```kotlin
// 导读：新 Activity 可以重新接管旧 store；没拿到才创建。不是通过 Bundle 序列化整个 ViewModel。
private fun ensureViewModelStore() {
    if (_viewModelStore == null) {
        val nc = lastNonConfigurationInstance as NonConfigurationInstances?
        if (nc != null) {
            // Restore the ViewModelStore from NonConfigurationInstances
            _viewModelStore = nc.viewModelStore
        }
        if (_viewModelStore == null) {
            _viewModelStore = ViewModelStore()
        }
```

**源码 · activity:1.9.3**　`ac!androidx/activity/ComponentActivity.kt:269-272`

```kotlin
// 导读：在销毁观察者内区分配置变化与最终结束。异常杀进程并不保证执行清理回调。
// And clear the ViewModelStore
if (!isChangingConfigurations) {
    viewModelStore.clear()
}
```

**源码 · lifecycle-viewmodel-android:2.8.7**　`vm!commonMain/androidx/lifecycle/viewmodel/internal/ViewModelProviderImpl.kt:51-57`

```kotlin
// 导读：类型兼容才返回；重新查询时 Factory 还有可选钩子，不等于它重新创建了对象。
val viewModel = store[key]
if (modelClass.isInstance(viewModel)) {
    if (factory is ViewModelProvider.OnRequeryFactory) {
        factory.onRequery(viewModel!!)
    }
    return viewModel as T
} else {
```

**源码 · lifecycle-viewmodel-android:2.8.7**　`vm!commonMain/androidx/lifecycle/viewmodel/internal/ViewModelProviderImpl.kt:62-65`

```kotlin
// 导读：先把 key 放进创建参数，再创建并存入。普通默认 key 从 modelClass 推出。
val extras = MutableCreationExtras(extras)
extras[ViewModelProviders.ViewModelKey] = key

return createViewModel(factory, modelClass, extras).also { vm -> store.put(key, vm) }
```

把命中条件写成 `同一 store + 同一 key + 类型兼容`。两个 Provider 包装同一 store 可以命中；两个 Fragment 各取自身 store 会分开。Kotlin `by viewModels()` 只是延迟取值的入口，Java `new ViewModelProvider(owner).get(...)` 也依赖 owner。若同 key 换不兼容类并成功创建，`ViewModelStore.kt:42–45` 替换时会清理旧实例。

**源码 · lifecycle-viewmodel-savedstate:2.8.7**　`sv!androidx/lifecycle/SavedStateHandleSupport.kt:68-70`

```kotlin
// 导读：优先找已有 handle，缺失时消费对应 key 的恢复值，结合默认参数构建。
return viewModel.handles[key] ?: SavedStateHandle.createHandle(
    provider.consumeRestoredStateForKey(key), defaultArgs
).also { viewModel.handles[key] = it }
```

进程重建时旧 store 不在了。系统若保留并恢复任务状态，且值曾在保存时机被捕获，新 VM 可以通过 handle 恢复查询词，再从 Room 读大列表。不要把最后一次赋值当成同步写盘保证，更不能把用户主动关闭任务等同于系统重建。Activity 引用被长寿命 VM 留住反而会泄漏旧页面。

### 旋转传递的是哪个对象？杀进程留下的又是什么？

此前只看新 Activity 取回 store，容易误以为 `ViewModelProvider` 有一张进程级静态表。再从旧宿主的交出端读一次：

**源码 · activity:1.9.3**　`ac!androidx/activity/ComponentActivity.kt:366-373`

```kotlin
// 导读：既没有自定义对象也没有 store 时无需保留；否则把 store 引用放进 NonConfigurationInstances。传的是同一个对象，不是它的序列化内容。
    if (viewModelStore == null && custom == null) {
        return null
    }
    val nci = NonConfigurationInstances()
    nci.custom = custom
    nci.viewModelStore = viewModelStore
    return nci
}
```

**源码 · lifecycle-viewmodel-android:2.8.7**　`vm!commonMain/androidx/lifecycle/ViewModelStore.kt:42-45`

```kotlin
// 导读：同一字符串 key 被新实例占用时，旧对象会收到 clear；不同 key 是另一份记录，不走这条替换清理。
public fun put(key: String, viewModel: ViewModel) {
    val oldViewModel = map.put(key, viewModel)
    oldViewModel?.clear()
}
```

**源码 · lifecycle-viewmodel-savedstate:2.8.7**　`sv!androidx/lifecycle/SavedStateHandleSupport.kt:180-188`

```kotlin
// 导读：这是创建新 handle 需要恢复数据时的路径：先准备恢复区，按 key 取出并消费，不是留在这里反复读。
fun consumeRestoredStateForKey(key: String): Bundle? {
    performRestore()
    return restoredState?.getBundle(key).also {
        restoredState?.remove(key)
        if (restoredState?.isEmpty == true) {
            restoredState = null
        }
    }
}
```

设原页面为 A1，store=S1，ViewModel=V1，查询词 q 已保存，列表只在 V1 内存中。对照三种实验：

- **配置重建**：A2 接管 S1，同 key、同类型仍查到 V1。列表仍在，不足以证明 SavedStateHandle 工作了。
- **进程重建并恢复同一任务**：A3 只能创建 S2 和 V2。保存快照里的 q 可重新得到；大列表要从仓库重新查询。快照未捕获的新输入不会因写过内存就必然存在。
- **同一宿主改 key**：即使 S1 还在，查的是另一个槽，可能得到 V3。旧实例不因新 key 出现自动清理；无上限地按搜索词建 VM 会让表持续增长。

诊断时同时记录 PID、Activity 身份、store 身份、实际 key、实例标识和快照标记。跨进程不能靠 `identityHashCode` 数值相同证明同一实例。Activity 1.9.3 的保留路径与 Lifecycle 2.8.7 的查找路径分属两个 artifact。

## 设计模式与取舍

Provider 配合 Factory 与按 owner 划分的对象仓库；SavedState 是重建所需的 Memento 式快照。保留身份和重建数据是两种机制。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | VM 持有 UI 状态，持久仓库保存业务事实。 |
| OCP | 自定义 Factory 扩展构造，不改变查找规则。 |
| LSP | Factory 必须返回约定类型且尊重创建参数。 |
| ISP | 只传需要的参数，不把整个 Activity 塞进 VM。 |
| DIP | 构造器依赖仓库接口，便于替换和恢复。 |
| LoD | 页面不自行索引 store 内部 map。 |

## 易混点与验证

- **onCleared 与 onDestroy**：配置重建可有后者而无前者；直接杀进程两者都不能依赖。
- **SavedState 与数据库**：少量可恢复输入和长期可靠数据有不同成本、时机与容量。
- **验证（设备）**：记录 PID、owner/VM 身份、handle 中的词。比较旋转与后台进程回收后从保留任务恢复；“不保留活动”不是杀进程实验。

[闭卷练习 20](../exercises/20-view-model.md) · ← [19 LifecycleRegistry 与 repeatOnLifecycle：何时重新收集](19-lifecycle.md) · [内容目录](../CONTENTS.md) · [21 LiveData：连续 postValue 为什么少通知一次](21-live-data.md) →
