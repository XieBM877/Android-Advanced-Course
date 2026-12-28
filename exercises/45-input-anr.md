# 练习 45 · InputDispatcher、ANR 与 SurfaceFlinger：三个时钟

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

应用 10 ms 已确认输入，150 ms 后才呈现新画面，能仅据此判输入超时吗？

## 2. 改变条件

触摸 listener 返回 false，系统一定认为未确认吗？

## 3. 排障与设计

启动时 ANR 却没有对应触摸回调，如何缩小范围？

[回讲义](../lessons/45-input-anr.md) · 做完再看 [独立答案](../answers/45-input-anr.md)
