# 练习 38 · withContext 与 Main.immediate：在哪个栈恢复

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

同一个 Main Looper，普通 Main 和 immediate 的 isDispatchNeeded 分别是什么？

## 2. 改变条件

只给 withContext 增加 CoroutineName，一定切线程吗？

## 3. 排障与设计

回到 UI 前取消导致文件句柄积压，如何修？

## 4. 两个时钟

已经在主 Looper 调用 Main.immediate，块里的 delay(100) 能否因此立即通过？

[回讲义](../lessons/38-dispatcher.md) · 做完再看 [独立答案](../answers/38-dispatcher.md)
