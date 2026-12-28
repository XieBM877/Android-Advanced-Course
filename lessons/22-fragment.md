# 22 · Fragment 与 Activity Result：页面还在，View 怎么没了

← [21 LiveData：连续 postValue 为什么少通知一次](21-live-data.md) · [内容目录](../CONTENTS.md) · [23 Navigation：同一目的地为何有两个 ViewModel](23-navigation.md) →

> **本课目标**：拆分两个 owner，定位结果交付和清理点。在仓库根目录运行 `python3 tools/study.py show 22` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

回退栈里的 Fragment 实例没变，旧 binding 却崩了。Fragment 和它的一轮 View 有不同的终点；外部页面返回的结果也未必在原来的 View 上消费。

## 先走调用链

```text
FragmentStateManager.destroyFragmentView → Fragment.performDestroyView → View owner ON_DESTROY → onDestroyView → 清框架引用
Activity Result 生命周期注册：register → ON_START 安装 callback → launch → dispatchResult → doDispatch
若暂时无可交付 callback：保存待交付结果 → 下次 ON_START 消费；ON_DESTROY 注销
```

```mermaid
sequenceDiagram
    participant A as Fragment
    participant B as 旧View
    participant C as 系统
    participant D as 结果注册表
    participant E as 新View
    A->>B: 建立第一轮观察
    A->>B: 销毁 View owner 并清引用
    C->>D: 暂存返回内容
    A->>E: 建立第二轮观察
    D-->>A: START 时交付
    A->>E: 按当前状态渲染
```

## 对着源码推演

**源码 · fragment:1.5.4**　`fr!androidx/fragment/app/Fragment.java:3329-3338`

```java
// 导读：满足状态条件时先通知 View owner 销毁，再调用业务 onDestroyView，Fragment 自身退回 CREATED。
void performDestroyView() {
    mChildFragmentManager.dispatchDestroyView();
    if (mView != null && mViewLifecycleOwner.getLifecycle().getCurrentState()
                    .isAtLeast(Lifecycle.State.CREATED)) {
        mViewLifecycleOwner.handleLifecycleEvent(Lifecycle.Event.ON_DESTROY);
    }
    mState = CREATED;
    mCalled = false;
    onDestroyView();
    if (!mCalled) {
```

**源码 · fragment:1.5.4**　`fr!androidx/fragment/app/FragmentStateManager.java:745-752`

```java
// 导读：框架随后清自己的 View 引用，并不能替你清理 Fragment 字段或第三方 listener。
mFragment.performDestroyView();
mDispatcher.dispatchOnFragmentViewDestroyed(mFragment, false);
mFragment.mContainer = null;
mFragment.mView = null;
// Set here to ensure that Observers are called after
// the Fragment's view is set to null
mFragment.mViewLifecycleOwner = null;
mFragment.mViewLifecycleOwnerLiveData.setValue(null);
```

举例：F1 创建 V1，导航到详情时 V1 被销毁但 F1 留在栈内；返回时 F1 创建 V2。若在每次 onViewCreated 都用 F1 本身观察 LiveData，旧 observer 可能还在，回到活跃状态便重复工作。把 UI 观察绑定到 `viewLifecycleOwner`，并在 `onDestroyView` 清掉 `_binding` 与长期外部监听。

**源码 · activity:1.9.3**　`ac!androidx/activity/result/ActivityResultRegistry.kt:100-107`

```kotlin
// 导读：带 LifecycleOwner 的注册在 START 安装回调，并检查该 key 的已解析结果。
val observer = LifecycleEventObserver { _, event ->
    if (Lifecycle.Event.ON_START == event) {
        keyToCallback[key] = CallbackAndContract(callback, contract)
        if (parsedPendingResults.containsKey(key)) {
            @Suppress("UNCHECKED_CAST")
            val parsedPendingResult = parsedPendingResults[key] as O
            parsedPendingResults.remove(key)
            callback.onActivityResult(parsedPendingResult)
```

**源码 · activity:1.9.3**　`ac!androidx/activity/result/ActivityResultRegistry.kt:368-378`

```kotlin
// 导读：普通原始结果需匹配回调和已 launch 的 key，否则先以 ActivityResult 放入待交付区。
if (callbackAndContract?.callback != null && launchedKeys.contains(key)) {
    val callback = callbackAndContract.callback
    val contract = callbackAndContract.contract
    callback.onActivityResult(contract.parseResult(resultCode, data))
    launchedKeys.remove(key)
} else {
    // Remove any parsed pending result
    parsedPendingResults.remove(key)
    // And add these pending results in their place
    pendingResults.putParcelable(key, ActivityResult(resultCode, data))
}
```

`ActivityResultRegistry.kt:120–124` 在 STOP 移除当前 callback，DESTROY 注销。Fragment 的 `registerForActivityResult` 通常应在初始化阶段无条件、以稳定顺序注册，而不是点击时才注册。返回后优先把数据交给状态层，不闭包捕获 V1。Java 和 Kotlin 都把输入输出转换交给 ActivityResultContract，注册时机和启动时机是两件事。

## 设计模式与取舍

双生命周期是两套 Observer。ActivityResultContract 像 Adapter，Registry 按 key 将系统结果路由到当前接收者；保存的是可交付信息，不是旧 View。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 注册、解析结果、渲染和清理分开。 |
| OCP | 新增 Contract 可支持不同结果格式。 |
| LSP | 替换 Contract 应保留输入输出和取消结果的含义。 |
| ISP | 只向按钮提供 launch 能力，不交出 Registry。 |
| DIP | 将解析和状态更新从具体界面中拆出。 |
| LoD | 别从回调穿透 FragmentManager 寻找某个旧 View。 |

## 易混点与验证

- **Fragment 销毁与 View 销毁**：后者可先发生且发生多次；不是所有导航都一定销毁 View。
- **STOP 与注销**：暂时移除 callback 和最终 unregister 不同，待交付也不是无限事件队列。
- **验证（设备）**：同时记录 Fragment、View owner、binding 的身份。导航往返两次并从外部选择器取消一次，检查每轮只有一个 UI 观察者。

[闭卷练习 22](../exercises/22-fragment.md) · ← [21 LiveData：连续 postValue 为什么少通知一次](21-live-data.md) · [内容目录](../CONTENTS.md) · [23 Navigation：同一目的地为何有两个 ViewModel](23-navigation.md) →
