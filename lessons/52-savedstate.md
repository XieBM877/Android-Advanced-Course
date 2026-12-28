# 52 · SavedStateRegistry、Activity Result 与 Lifecycle 测试

← [51 App Startup、AppCompat 与 Core KTX：启动隐形成本](51-startup.md) · [内容目录](../CONTENTS.md) · [53 View Binding 与 Data Binding：生成代码与重新绑定](53-binding.md) →

> **本课目标**：用可控生命周期验证恢复键和结果时机。在仓库根目录运行 `python3 tools/study.py show 52` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

旋转后两个组件都去取同一个恢复 key，后者为什么拿不到？SavedStateRegistry 的 consume 更接近领取一次信封，不是对可反复查的数据库做 get。

> **源码范围**：SavedState 1.2.0、Activity 1.9.3、Lifecycle 测试库 2.8.7。恢复、结果交付与测试状态推进分开观察。

## 先走调用链

```text
保存：宿主 performSave → 遍历注册 provider → 写入 Bundle
恢复：宿主 restore → 按 key consume → 移除该份快照
结果交付：ActivityResultRegistry 注册 → START 交付 → STOP 移除 callback；测试 owner 驱动状态
```

```mermaid
sequenceDiagram
    participant A as 宿主
    participant B as Registry
    participant C as 新宿主
    participant D as 组件甲
    participant E as 组件乙
    participant F as 测试
    participant G as Owner
    A->>B: 保存所有提供者的数据
    C->>B: 安装恢复 Bundle
    D->>B: 消费 key K
    B-->>D: 返回并移除
    E->>B: 再读 K 得空
    F->>G: 推进 START 验证交付
```

## 对着源码推演

**源码 · savedstate:1.2.0**　`ss!androidx/savedstate/SavedStateRegistry.kt:244-251`

```kotlin
// 导读：保存时才向 provider 要值。最后一次内存修改不保证已经进入这份快照。
    this.components.iteratorWithAdditions()
while (it.hasNext()) {
    val (key, value) = it.next()
    components.putBundle(key, value.saveState())
}
if (!components.isEmpty) {
    outBundle.putBundle(SAVED_COMPONENTS_KEY, components)
}
```

**源码 · savedstate:1.2.0**　`ss!androidx/savedstate/SavedStateRegistry.kt:71-82`

```kotlin
// 导读：isRestored 是前置条件，取完立刻 remove，剩余为空时连容器也置空。
fun consumeRestoredStateForKey(key: String): Bundle? {
    check(isRestored) {
        ("You can consumeRestoredStateForKey " +
            "only after super.onCreate of corresponding component")
    }
    if (restoredState != null) {
        val result = restoredState?.getBundle(key)
        restoredState?.remove(key)
        if (restoredState?.isEmpty != false) {
            restoredState = null
        }
        return result
```

结合第 20 课，VM 留存时可以完全没有“重新消费”的需求；进程重建时新 VM 才需要从恢复信息构建输入。Activity Result 也要处理跨重建的身份，但 key 与业务的保存 key 不是同一个命名协议。

**源码 · activity:1.9.3**　`ac!androidx/activity/result/ActivityResultRegistry.kt:109-116`

```kotlin
// 导读：原始结果从自己的 pending 区取出并移除，再交给 Contract 解析，不能用额外一份 View 字段当可靠信箱。
val pendingResult = BundleCompat.getParcelable(pendingResults, key,
    ActivityResult::class.java)
if (pendingResult != null) {
    pendingResults.remove(key)
    callback.onActivityResult(
        contract.parseResult(
            pendingResult.resultCode,
            pendingResult.data
```

**源码 · lifecycle-runtime-testing:2.8.7**　`lct!androidx/lifecycle/testing/TestLifecycleOwner.kt:84-88`

```kotlin
// 导读：在指定 dispatcher 推进生命周期，适合构造不依赖真实时间的测试。该对象本身不是完整 Activity 或 SavedStateRegistryOwner。
suspend fun setCurrentState(state: Lifecycle.State) {
    withContext(coroutineDispatcher) {
        lifecycleRegistry.currentState = state
    }
}
```

测试分两层：纯事件门控用 TestLifecycleOwner 和可控 Registry；保存恢复需真正带 registry 的测试 owner 或 Activity 重建。依次注册、启动、离开、投结果、再启动、销毁，断言回调次数和宿主身份。Java 用 LifecycleRegistry 同样可驱动事件，注意线程限制。

### 恢复出来但这次还没消费的 K，下一次重建会丢吗？

**源码 · savedstate:1.2.0**　`ss!androidx/savedstate/SavedStateRegistry.kt:238-243`

```kotlin
// 导读：performSave 先把未消费的 restoredState 复制到临时组件 Bundle，再遍历当前已注册的保存提供者。
fun performSave(outBundle: Bundle) {
    val components = Bundle()
    if (restoredState != null) {
        components.putAll(restoredState)
    }
    val it: Iterator<Map.Entry<String, SavedStateProvider>> =
```

假设上一轮保存 `K → 7`，这轮整个页面没展开详情。对照同一次正常保存的三个分支：

| 本轮对 K 做了什么 | 复制旧恢复区之后 | 再运行当前 providers 后 |
|---|---|---|
| 没消费，没注册 | 7 | 仍是 7 |
| 已消费，没有重新提供 | 无 | 无 |
| 没消费，新 provider 返回 9 | 7 | 同名槽被这次保存的 9 覆盖 |

“消费一次”仅对这一份恢复区成立；它不意味着尚未领取时必须在下一次保存中丢弃。也不是永久存储，宿主根本没保存或任务被移除时不能套表。

**源码 · lifecycle-runtime-testing:2.8.7**　`lct!androidx/lifecycle/testing/TestLifecycleOwner.kt:68-76`

```kotlin
// 导读：测试 owner 的同步属性访问用 runBlocking。若调度器必须由当前被阻塞的测试线程推进，就可能卡在测试而非业务逻辑。
public var currentState: Lifecycle.State
    get() = runBlocking(coroutineDispatcher) {
        lifecycleRegistry.currentState
    }
    set(value) {
        runBlocking(coroutineDispatcher) {
            lifecycleRegistry.currentState = value
        }
    }
```

在使用受控 dispatcher 的挂起测试里优先考虑上文的 `setCurrentState` 挂起入口并正确推进调度器。要验证表中三条路径，必须实际携带 SavedStateRegistry 做两轮保存与恢复；只推进 Lifecycle 并不检验快照。

## 设计模式与取舍

Memento 提供快照，Registry 做分发，测试替身控制时间。多个模块争同一 key 会把时序耦合变成隐形接口。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 恢复输入与重建资源分开。 |
| OCP | 新增 provider 使用独立命名空间。 |
| LSP | 测试 owner 必须实现真正需要的能力。 |
| ISP | 只测生命周期不要伪造整个页面。 |
| DIP | 注册逻辑依赖 owner 与 registry 接口。 |
| LoD | 不要窃取别的模块保存的内部 key。 |

## 易混点与验证

- **consume 与当前状态**：读走的是恢复输入，不是注销 provider。
- **事件重放与进程重建**：同一 owner 再 START 不等于创建全新对象。
- **验证**：先写一个同 key 读两次的测试，再换新宿主和新快照，不用 sleep 估算事件生效时间。

[闭卷练习 52](../exercises/52-savedstate.md) · ← [51 App Startup、AppCompat 与 Core KTX：启动隐形成本](51-startup.md) · [内容目录](../CONTENTS.md) · [53 View Binding 与 Data Binding：生成代码与重新绑定](53-binding.md) →
