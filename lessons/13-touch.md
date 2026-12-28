# 13 · ViewGroup：孩子为什么收到 CANCEL

← [12 ViewRootImpl：从 requestLayout 到一帧](12-view-root.md) · [内容目录](../CONTENTS.md) · [14 Service、BroadcastReceiver、ContentProvider：谁在主线程](14-components.md) →

> **本课目标**：沿一次手势跟踪 TouchTarget、拦截和坐标系。在仓库根目录运行 `python3 tools/study.py show 13` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

子按钮收到了 DOWN，却没有等到 UP。它不一定丢了事件：父容器可能在 MOVE 判断出拖动，给原目标发送了 CANCEL。先限定单指、普通触控、不涉及系统返回手势。

> **源码范围**：Android SDK 35 rev 1。

## 先走调用链

```text
UI：Activity.dispatchTouchEvent → Window.superDispatchTouchEvent → DecorView → ViewGroup.dispatchTouchEvent
DOWN：检查拦截 → 命中测试 → 子 dispatch 返回 true → addTouchTarget
MOVE：有目标时再检查拦截 → 若拦截则给原来的子 View 发 CANCEL 并移除目标 → 后续无目标事件由父处理
```

```mermaid
sequenceDiagram
    participant A as 父容器
    participant B as 子View
    A->>B: 派发 DOWN
    B-->>A: 消费并登记目标
    A->>B: 派发阈值内 MOVE
    A->>A: 决定拦截后续拖动
    A->>B: 发送 CANCEL 并移除目标
    A->>A: 处理后续 MOVE 与 UP
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewGroup.java:2655-2665`

```java
// 导读：DOWN 或仍有子目标时才考虑这次拦截。该版本有系统返回手势例外。
if (actionMasked == MotionEvent.ACTION_DOWN || mFirstTouchTarget != null) {
    final boolean disallowIntercept = (mGroupFlags & FLAG_DISALLOW_INTERCEPT) != 0;
    final boolean isBackGestureInProgress = (viewRootImpl != null
            && viewRootImpl.getOnBackInvokedDispatcher().isBackGestureInProgress());
    if (!disallowIntercept || isBackGestureInProgress) {
        // Allow back to intercept touch
        intercepted = onInterceptTouchEvent(ev);
        ev.setAction(action); // restore action in case it was changed
    } else {
        intercepted = false;
    }
```

先分两层决策：`onInterceptTouchEvent` 是父亲决定要不要拦，`dispatchTouchEvent` 的返回值描述这次分发是否被处理。DOWN 没拦也不保证某个孩子拿到后续事件，它得在命中后成功消费才会留下记录。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewGroup.java:2765-2769`

```java
// 导读：保存目标与 pointer 位集，记住该 DOWN 已经派发，避免同轮重复派发。
mLastTouchDownX = x;
mLastTouchDownY = y;
newTouchTarget = addTouchTarget(child, idBitsToAssign);
alreadyDispatchedToNewTouchTarget = true;
break;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewGroup.java:2806-2816`

```java
// 导读：intercepted 也会导致 cancelChild，移除的是原目标，不是删除整个 View。
final boolean cancelChild = resetCancelNextUpFlag(target.child)
        || intercepted;
if (dispatchTransformedTouchEvent(ev, cancelChild,
        target.child, target.pointerIdBits)) {
    handled = true;
}
if (cancelChild) {
    if (predecessor == null) {
        mFirstTouchTarget = next;
    } else {
        predecessor.next = next;
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewGroup.java:3091-3099`

```java
// 导读：暂时改为 ACTION_CANCEL，交给孩子，之后恢复原 action。取消时别依赖坐标做点击判定。
final int oldAction = event.getAction();
if (cancel || oldAction == MotionEvent.ACTION_CANCEL) {
    event.setAction(MotionEvent.ACTION_CANCEL);
    if (child == null) {
        handled = super.dispatchTouchEvent(event);
    } else {
        handled = child.dispatchTouchEvent(event);
    }
    event.setAction(oldAction);
```

一次轨迹：DOWN 子接住；MOVE1 在阈值内交子；MOVE2 父首次拦截，旧子收到 CANCEL；MOVE3、UP 没有子目标，由父作为普通 View 处理。**不要假设触发拦截的同一个 MOVE2 还会原样再进父 onTouchEvent。** 父可在拦截判断时存下起点。子在 CANCEL 必须清除按压、拖拽和长按定时器。

普通无变换路径 `ViewGroup.java:3123–3129` 对事件做偏移：父坐标 x=80，scrollX=10，child.left=30，子局部 x=60。遇到矩阵变换或多指拆分还有其他分支。Kotlin 的触摸 listener 返回 true 和 Java 一样表示消费，非空 listener 并不必然拦掉 onTouchEvent。

### 按下时命中的控件，为什么下一次 MOVE 不再按坐标重新挑选？

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewGroup.java:2750-2753`

```java
// 导读：候选命中范围后还要实际派发并被处理，才进入记录目标的成功分支。被触到和拿到整段手势是两步。
resetCancelNextUpFlag(child);
if (dispatchTransformedTouchEvent(ev, false, child, idBitsToAssign)) {
    // Child wants to receive touch within its bounds.
    mLastTouchDownTime = ev.getDownTime();
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewGroup.java:3123-3129`

```java
// 导读：无矩阵变换、可复用原事件时，向下派发前换成本地坐标，回来后再还原。
final float offsetX = mScrollX - child.mLeft;
final float offsetY = mScrollY - child.mTop;
event.offsetLocation(offsetX, offsetY);

handled = child.dispatchTouchEvent(event);

event.offsetLocation(-offsetX, -offsetY);
```

按单指、无额外变换推演：父坐标 x=80、父滚动量 10、子左边界 30，子收到 x=60。手指移到父坐标 150，即便已经离开子控件矩形，只要没有拦截或取消，已有目标仍可能收到局部 x=130 的 MOVE。**目标归属**与**当前位置是否仍算一次有效点击**由不同代码判断。孩子可以取消 pressed 而仍是当前分发目标。

若异步记录轨迹，不要保留这个会被还原且可能回收的原始 MotionEvent 引用。记录当场取出的 `pointerId`、坐标和 action；需要复制事件时还须负责归还。第二根手指加入后 index 可变化，身份用 pointerId 跟踪，不要把单指例子当多指策略。

## 设计模式与取舍

树形分发像 Composite 上的责任传递，但目标会跨事件保留，不能用无状态的责任链概括整次手势。中途改判换来滚动灵活性，也要求双方正确处理取消。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 命中、拦截、点击反馈分开。 |
| OCP | 自定义冲突策略优先放在父拦截钩子。 |
| LSP | 自定义按钮保留取消和可访问性点击语义。 |
| ISP | 子控件只声明必要的手势协作需求。 |
| DIP | 阈值来自配置而非硬编码设备像素。 |
| LoD | 子控件不强转祖先来操纵其私有滑动状态。 |

## 易混点与验证

- **CANCEL 与 UP**：都要清理，只有符合点击条件的正常结束才应触发点击。
- **禁止拦截与保证消费**：requestDisallowInterceptTouchEvent 不是强制给当前子创建目标，新的 DOWN 也会重置本轮状态。
- **验证（设备）**：逐层打印 actionMasked、局部坐标、拦截返回值、dispatch 返回值。比较轻点与超过 touch slop 的拖动，复杂手势再加 pointerId。

[闭卷练习 13](../exercises/13-touch.md) · ← [12 ViewRootImpl：从 requestLayout 到一帧](12-view-root.md) · [内容目录](../CONTENTS.md) · [14 Service、BroadcastReceiver、ContentProvider：谁在主线程](14-components.md) →
