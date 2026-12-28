# 63 · Car App 与 TV：为什么触摸页面不能照搬

← [62 Glance 与 Wear：低功耗界面的更新预算](62-glance-wear.md) · [内容目录](../CONTENTS.md) · [32 列表页：慢请求、旋转、重试与过期响应](32-feed.md) →

> **本课目标**：分开模板协议和焦点驱动的交互模型。在仓库根目录运行 `python3 tools/study.py show 63` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

手机列表靠触摸位置，TV 靠焦点与确认键，车载宿主还可能只接受语义模板。强行复用同一个 View 树，会把设备交互约束错误地混进业务模型。

> **源码范围**：Car App 1.4.0、TV Material 1.0.0。车载模板和 TV 焦点是两条独立路径。

## 先走调用链

```text
Car App：Screen.invalidate → 生命周期判断 → AppManager 请求更新 → 宿主请求模板 → onGetTemplate
TV：Surface → Focus 与 Press 状态 → KeyEvent → 判定长按或普通确认 → 发业务动作
```

```mermaid
sequenceDiagram
    participant A as 业务状态
    participant B as 车载Screen
    participant C as 车载宿主
    participant D as 遥控器
    participant E as TV表面
    A->>B: 展示状态变更
    B->>C: 请求刷新
    C->>B: 获取模板
    D->>E: 焦点移动与确认
    E->>A: 只提交确定的动作
```

## 对着源码推演

**源码 · app:1.4.0**　`car!androidx/car/app/Screen.java:104-108`

```java
// 导读：未达 STARTED 不会通过这里发起刷新。业务事实不应该只存在于一次 invalidate 调用中。
public final void invalidate() {
    if (getLifecycle().getCurrentState().isAtLeast(State.STARTED)) {
        mCarContext.getCarService(AppManager.class).invalidate();
    }
}
```

**源码 · app:1.4.0**　`car!androidx/car/app/Screen.java:358-364`

```java
// 导读：宿主取模板时再调用 onGetTemplate。模板由当前状态构建，不能把桌面任意自绘控件当作可直接搬来的协议。
TemplateWrapper getTemplateWrapper() {
    Template template = onGetTemplate();

    TemplateWrapper wrapper;
    if (mUseLastTemplateId && mTemplateWrapper != null) {
        wrapper =
                TemplateWrapper.wrap(
```

**源码 · tv-material:1.0.0**　`tv!androidx/tv/material3/Surface.kt:526-534`

```kotlin
// 导读：失去焦点时处理未释放的 Press 交互。焦点变化与“已经点击”不是一回事。
this.onFocusChanged {
        if (!it.isFocused && isPressed) {
            coroutineScope.launch {
                interactionSource.emit(PressInteraction.Release(pressInteraction))
            }
        }
    }
    .onKeyEvent { keyEvent ->
        if (AcceptableKeys.contains(keyEvent.nativeKeyEvent.keyCode)) {
```

**源码 · tv-material:1.0.0**　`tv!androidx/tv/material3/Surface.kt:554-563`

```kotlin
// 导读：普通抬键与已判定长按分开，避免一次长按在松手时再触发一次普通点击。
NativeKeyEvent.ACTION_UP -> {
    if (!isLongClick) {
        coroutineScope.launch {
            interactionSource.emit(
                PressInteraction.Release(pressInteraction)
            )
        }
        onClick?.invoke()
    } else isLongClick = false
}
```

做一个收藏入口，公共层只需要 `select(id)` 和 `toggleFavorite(id)` 等明确动作。TV 的高亮焦点应该随真实条目 ID 恢复，不能靠行号；Car 端收到可用刷新机会再产生合适模板。两条源码路径来自不同 artifact，是平台适配对照，不是一条跨设备调用栈。Java 模板和 Kotlin Compose 可以共用不可变业务状态。

### 按住遥控器为什么可能看到多次 DOWN，却只提交一次动作？

**源码 · tv-material:1.0.0**　`tv!androidx/tv/material3/Surface.kt:535-551`

```kotlin
// 导读：本课的 tv-material 1.0.0 实现在按键属于接受集合时分辨 repeatCount。0 产生按压反馈，1 还必须有 onLongClick 才会标记长按并执行它。
when (keyEvent.nativeKeyEvent.action) {
    NativeKeyEvent.ACTION_DOWN -> {
        when (keyEvent.nativeKeyEvent.repeatCount) {
            0 ->
                coroutineScope.launch {
                    interactionSource.emit(pressInteraction)
                }
            1 ->
                onLongClick?.let {
                    isLongClick = true
                    coroutineScope.launch {
                        interactionSource.emit(
                            PressInteraction.Release(pressInteraction)
                        )
                    }
                    it.invoke()
                }
```

固定输入为同一个可接受的键，焦点未移走，按次序收到 DOWN(0)、DOWN(1)、DOWN(2)、UP。设置长按回调时，第一次重复进入长按分支，后面的重复不再按这个分支调用，UP 清标记而不再触发普通点击。若未提供长按回调，第一次重复也不会把 isLongClick 置为 true，UP 仍可能执行普通点击。这里不是按固定毫秒数推断所有电视设备的行为。

**源码 · app:1.4.0**　`car!androidx/car/app/Screen.java:365-371`

```java
// 导读：换到车载模板，符合条件时复用上一个模板 ID，随后清掉一次性复用标记。模板对象、模板 ID 与业务操作 ID 并不是同一身份。
                    template, getLastTemplateInfo(mTemplateWrapper).getTemplateId());
} else {
    wrapper = TemplateWrapper.wrap(template);
}
mUseLastTemplateId = false;

mTemplateWrapper = wrapper;
```

因此两端去重的信号也不同：TV 先把一组按键解释成一个动作，车载端按主机模板契约更新展示，真正对外写入仍用业务操作 ID。不能拿按键重复计数或模板 ID 当全局幂等键。

## 设计模式与取舍

Adapter 将同一业务意图投影成不同交互协议。多写一层适配可以减少业务分叉，但不能替代实际设备的可用性检查。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 输入识别和领域操作分开。 |
| OCP | 新宿主增加适配而不复制业务用例。 |
| LSP | 不同输入方式应得到等价业务结果。 |
| ISP | 只呈现该宿主能表达的能力。 |
| DIP | 领域层不依赖焦点或车载模板类。 |
| LoD | 业务不窥探宿主的刷新队列。 |

## 易混点与验证

- **focus 与 click**：移动焦点只改变候选，不应立即触发购买等不可逆动作。
- **模板刷新与 View 重绘**：前者还受宿主协议与生命周期控制。
- **验证**：测试按下后移焦、长按再松开、列表重排与恢复；车载端分别在 STARTED 前后改变状态并检查下一次模板内容。

[闭卷练习 63](../exercises/63-car-tv.md) · ← [62 Glance 与 Wear：低功耗界面的更新预算](62-glance-wear.md) · [内容目录](../CONTENTS.md) · [32 列表页：慢请求、旋转、重试与过期响应](32-feed.md) →
