# 解析 12 · ViewRootImpl：从 requestLayout 到一帧

[题面](../exercises/12-view-root.md) · [源码与讲义](../lessons/12-view-root.md)

## 1. 手推

100。当前边界尚未改变，160 是新测量结果。随后父级若按 160 摆放，width 才会变。

## 2. 改变条件

不必然。父级与 root 的预约会合并；一次遍历也可能因约束测多次。统计 traversal 与每个子 View 的 onMeasure 两种事件才有意义。

## 3. 排障与设计

先从 trace 分开主线程的 measure/layout/draw 和 RenderThread。用相同数据用简单绘制替换原绘制作对照；若布局段仍长，查是否频繁 requestLayout、重复测量，而非继续优化画笔。

## 4. 绘制取消

先核实窗口可见、预绘制监听结果与 cancelAndRedraw。若帧在进入 performDraw 前被取消，优化 onDraw 没有触及原因。检查等待条件的失败和退出路径。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
