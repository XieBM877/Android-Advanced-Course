# 12 · ViewRootImpl：从 requestLayout 到一帧

← [43 ATMS 与 WMS：启动成功为什么还没有首帧](43-atms.md) · [内容目录](../CONTENTS.md) · [13 ViewGroup：孩子为什么收到 CANCEL](13-touch.md) →

> **本课目标**：找到合帧点，区分测量、布局、绘制与真正呈现。在仓库根目录运行 `python3 tools/study.py show 12` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

刚改完 `layoutParams` 就读 `width`，读到的还是旧值。原因是**请求布局不是执行布局**。先沿第 09 课预约的 traversal 找负责窗口根节点的对象。

> **源码范围**：Android SDK 35 rev 1。

## 先走调用链

```text
UI：View.requestLayout → 向父级传播 → ViewRootImpl.requestLayout → scheduleTraversals
帧回调：TraversalRunnable.run → doTraversal → performTraversals
需要各阶段时：performMeasure → 根 View.measure；performLayout → 根 View.layout；performDraw → draw 路径
```

```mermaid
sequenceDiagram
    participant A as 子View
    participant B as ViewRootImpl
    participant C as 帧调度
    participant D as 视图树
    participant E as 渲染端
    A->>B: 向上传播 requestLayout
    B->>C: 合并预约
    C-->>B: doTraversal
    B->>D: 必要时测量布局绘制
    D->>E: 记录并提交本帧工作
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:2423-2429`

```java
// 导读：checkThread 校验根的所属线程。先标脏，再预约，当前方法没有直接算新宽高。
public void requestLayout() {
    if (!mHandlingLayoutInLayoutRequest) {
        checkThread();
        mLayoutRequested = true;
        scheduleTraversals();
    }
}
```

已 attach 的树里，请求可能在已有请求的父节点处合并；到达 root 也会受 `mTraversalScheduled` 保护。不要从调用 3 次 requestLayout 推出 3 次完整绘制。反过来，一次 traversal 中为解决约束又可能测量多次。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:4683-4690`

```java
// 导读：容器把约束向下交给根 View，再把测量结果读回来。此刻得到的是 measured 尺寸。
Trace.traceBegin(Trace.TRACE_TAG_VIEW, "measure");
try {
    mView.measure(childWidthMeasureSpec, childHeightMeasureSpec);
} finally {
    Trace.traceEnd(Trace.TRACE_TAG_VIEW);
}
mMeasuredWidth = mView.getMeasuredWidth();
mMeasuredHeight = mView.getMeasuredHeight();
```

`MeasureSpec` 将 mode 和 size 编在一个 int 里。父给 `AT_MOST 300`，子希望 180，若遵循常见 resolveSize 逻辑可得到 180；换 `EXACTLY 300` 则是 300。`UNSPECIFIED` 不表示最终一定为 0。Kotlin `measuredWidth` 读 Java getter，`width` 来自布局边界 `right - left`，两者回答的问题不同。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:4759-4765`

```java
// 导读：layout 给根设定四条边；容器的 onLayout 再决定子 View 放在哪里。
Trace.traceBegin(Trace.TRACE_TAG_VIEW, "layout");
try {
    host.layout(0, 0, host.getMeasuredWidth(), host.getMeasuredHeight());

    mInLayout = false;
    int numViewsRequestingLayout = mLayoutRequesters.size();
    if (numViewsRequestingLayout > 0) {
```

若子 View 已量为 180，旧边界还是 `[20,120]`，layout 前 `width=100` 并不矛盾。改变位置通常由父容器在 layout 放置。`performTraversals` 后段还有是否允许绘制等条件；硬件加速下记录绘制命令、RenderThread 工作、合成呈现是不同阶段。`onDraw` 返回不能当屏幕已经显示。

### 已经 measure 和 layout，为什么这一帧还没有 draw？

走到 `performTraversals` 尾部也不代表每次都能绘制。下面只看可见窗口的普通路径。区分单个 listener 的返回值与 `dispatchOnPreDraw` 汇总后的取消标志：前者返回 false 表示不放行，后者为 true 表示有取消请求。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:4169-4171`

```java
// 导读：除预绘制监听外，框架自身的同步绘制条件也可以决定重来，看到取消不能直接断定是哪一个监听器。
boolean cancelDueToPreDrawListener = mAttachInfo.mTreeObserver.dispatchOnPreDraw();
boolean cancelAndRedraw = cancelDueToPreDrawListener
         || (cancelDraw && mDrewOnceForSync);
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:4215-4220`

```java
// 导读：记录重排下一轮的原因；这里请求再遍历，并未递归同步执行 draw。
    mLastPerformTraversalsSkipDrawReason = cancelDueToPreDrawListener
        ? "predraw_" + mAttachInfo.mTreeObserver.getLastDispatchOnPreDrawCanceledReason()
        : "cancel_" + cancelReason;
    // Try again
    scheduleTraversals();
} else {
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/view/ViewRootImpl.java:4233-4236`

```java
// 导读：允许绘制后才进入这个调用点；没有异步绘制时还要处理同步请求。它仍然不是显示设备给出的呈现回执。
if (!performDraw(mActiveSurfaceSyncGroup)) {
    handleSyncRequestWhenNoAsyncDraw(mActiveSurfaceSyncGroup, mHasPendingTransactions,
            mPendingTransaction, mLastPerformDrawSkippedReason);
}
```

例：入口过渡等待图片尺寸，第一轮 listener 拒绝放行，布局已经可读；图片准备好后删除 listener，并在下一轮放行。如果失败路径从未改变条件，就会反复预约而看不到内容。给门控加上失败和超时降级。把 `onMeasure`、预绘制返回值、`onDraw` 和帧呈现分开记录，才能证伪“已经 layout 所以一定是 GPU 慢”。

## 设计模式与取舍

View 树具有 Composite 特征；measure/onMeasure、layout/onLayout 体现模板流程与可覆写钩子。父级掌握约束，子级掌握内容，代价是重复测量可能放大深层布局成本。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 把尺寸、摆放、像素绘制拆开。 |
| OCP | 自定义控件覆写钩子而非另建帧循环。 |
| LSP | 测量实现要尊重父规格与最小尺寸。 |
| ISP | 颜色变化只需刷新绘制，不强制外部重排。 |
| DIP | 将尺寸计算做成可测的纯逻辑。 |
| LoD | 子 View 不跨级修改祖父的内部布局状态。 |

## 易混点与验证

- **invalidate 与 requestLayout**：仅颜色变化通常用前者，影响期望大小的文字或 padding 变化可能需要后者；不要当成互斥开关。
- **post 与布局完成**：普通 post 是队列动作，不是“下次布局已完成”的契约；关心下一次 layout 可监听布局变化。
- **验证（设备）**：给同一个自定义 View 的 onMeasure、onLayout、onDraw 打点，记录规格、measuredWidth、width 和帧号。改变背景色与改变宽度做对照。

[闭卷练习 12](../exercises/12-view-root.md) · ← [43 ATMS 与 WMS：启动成功为什么还没有首帧](43-atms.md) · [内容目录](../CONTENTS.md) · [13 ViewGroup：孩子为什么收到 CANCEL](13-touch.md) →
