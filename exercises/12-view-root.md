# 练习 12 · ViewRootImpl：从 requestLayout 到一帧

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

旧边界 left=12、right=112，新 measuredWidth=160，尚未 layout，width 是多少？

## 2. 改变条件

一段同步代码连续请求三次布局，必定测量三次吗？

## 3. 排障与设计

滑动时每帧掉帧，如何排除自定义 onDraw？

## 4. 绘制取消

连续出现布局和预绘制回调，但没有真正绘制，应该直接优化 onDraw 吗？

[回讲义](../lessons/12-view-root.md) · 做完再看 [独立答案](../answers/12-view-root.md)
