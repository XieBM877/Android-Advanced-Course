# 62 · Glance 与 Wear：低功耗界面的更新预算

← [61 Media3：播放意图、实际播放与释放](61-media.md) · [内容目录](../CONTENTS.md) · [63 Car App 与 TV：为什么触摸页面不能照搬](63-car-tv.md) →

> **本课目标**：区分主机快照与可交互界面的节能策略。在仓库根目录运行 `python3 tools/study.py show 62` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

把手机上的每秒计时组件搬到桌面小组件和手表环境模式，为什么更新既不可靠又费电？这两套 API 没有直接调用关系，放在一起是为了比较两种由宿主决定更新机会的界面。

## 先走调用链

```text
Glance：update → 验证 AppWidgetId → 会话管理器 → 启动会话或通知现有会话
Wear：进入 ambient → 读取设备能力 → 简化显示 → 系统更新回调 → 退出后恢复交互
```

```mermaid
sequenceDiagram
    participant A as 业务存储
    participant B as Glance
    participant C as 会话
    participant D as 桌面宿主
    participant E as 手表系统
    participant F as 手表界面
    A->>B: 按实例请求更新
    B->>C: 不存在时创建，存在时刷新
    C->>D: 交付可展示内容
    E->>F: 进入低功耗模式
    E->>F: 条件允许时更新
    E-->>F: 恢复交互模式
```

## 对着源码推演

**源码 · glance-appwidget:1.1.1**　`gl!androidx/glance/appwidget/GlanceAppWidget.kt:109-115`

```kotlin
// 导读：先验证实例 ID。一个应用可有多份小组件，不能用一个全局内存变量表示所有实例配置。
suspend fun update(
    context: Context,
    id: GlanceId
) {
    require(id is AppWidgetId && id.isRealId) { "Invalid Glance ID" }
    update(context, id.appWidgetId)
}
```

**源码 · glance-appwidget:1.1.1**　`gl!androidx/glance/appwidget/GlanceAppWidget.kt:148-157`

```kotlin
// 导读：在会话管理的锁范围内选择启动或更新。这里的调用完成并不是证明桌面已在某毫秒呈现。
Tracing.beginGlanceAppWidgetUpdate()
val glanceId = AppWidgetId(appWidgetId)
sessionManager.runWithLock {
    if (!isSessionRunning(context, glanceId.toSessionKey())) {
        startSession(context, AppWidgetSession(this@GlanceAppWidget, glanceId, options))
        return@runWithLock
    }
    val session = getSession(glanceId.toSessionKey()) as AppWidgetSession
    session.updateGlance()
}
```

把倒计时建模成截止时间和时钟策略，宿主给更新机会时再计算剩余值，而不是假设每秒 callback 从未遗漏。若时间来自服务器还需定义校时；跨重启使用可恢复时间基准，避免将绝对时刻与本次启动的 uptime 混算。

**源码 · wear:1.3.0**　`wr!androidx/wear/ambient/AmbientLifecycleObserverImpl.kt:65-75`

```kotlin
// 导读：Wear 回调翻译设备低位色与防烧屏需求。它们不是所有设备都相同的固定参数。
override fun onEnterAmbient(ambientDetails: Bundle?) {
    val burnInProtection = ambientDetails?.getBoolean(
        WearableActivityController.EXTRA_BURN_IN_PROTECTION) ?: false
    val lowBitAmbient = ambientDetails?.getBoolean(
        WearableActivityController.EXTRA_LOWBIT_AMBIENT) ?: false
    callbackExecutor.run {
        callback.onEnterAmbient(AmbientLifecycleObserver.AmbientDetails(
            burnInProtectionRequired = burnInProtection,
            deviceHasLowBitAmbient = lowBitAmbient
        ))
    }
```

**源码 · wear:1.3.0**　`wr!androidx/wear/ambient/AmbientLifecycleObserverImpl.kt:78-84`

```kotlin
// 导读：进入、更新和退出是不同事件。交互阶段的动画与高频订阅应按状态明确停止和恢复。
override fun onUpdateAmbient() {
    callbackExecutor.run { callback.onUpdateAmbient() }
}

override fun onExitAmbient() {
    callbackExecutor.run { callback.onExitAmbient() }
}
```

设计上可共享业务快照与格式化规则，但不要共享一个始终以手机帧率工作的渲染循环。Java 和 Kotlin 入口都要把实例 ID、当前模式、必要状态显式保存，防止进程回收后一切归零。

## 设计模式与取舍

会话复用与宿主事件适配解决资源预算约束。代价是应用必须接受更新可能迟到，并定义过期信息如何展示。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 计算真实状态与请求展示分开。 |
| OCP | 设备能力驱动不同展示策略。 |
| LSP | 低功耗布局不得改变核心时间含义。 |
| ISP | 宿主只接收必要投影。 |
| DIP | 倒计时依赖可替换时钟。 |
| LoD | 不读取另一宿主的私有会话。 |

## 易混点与验证

- **update 与显示完成**：请求更新不是像素确认。
- **ambient 与普通背景**：低功耗显示有专门能力约束，不只是 Activity 不可见。
- **验证**：创建两个独立 widget，分别更新；用模拟时钟跳过多次 tick，再切换手表模式，验证剩余时间与订阅数量。

[闭卷练习 62](../exercises/62-glance-wear.md) · ← [61 Media3：播放意图、实际播放与释放](61-media.md) · [内容目录](../CONTENTS.md) · [63 Car App 与 TV：为什么触摸页面不能照搬](63-car-tv.md) →
