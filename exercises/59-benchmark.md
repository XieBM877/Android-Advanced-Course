# 练习 59 · Macrobenchmark、Perfetto 与内存：优化怎么验收

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

某次启动的主线程 80 ms 为 Runnable，实际 Running 5 ms，这段主要是自身计算吗？

## 2. 改变条件

一次 poll 返回 null，能证明旧 View 泄漏吗？

## 3. 排障与设计

启动 p95 下降但首次点击 p95 翻倍，应该如何决策？

## 4. 样本口径

额外方法跟踪那一轮更慢，是否必须把它加入正式十轮的 p95？

[回讲义](../lessons/59-benchmark.md) · 做完再看 [独立答案](../answers/59-benchmark.md)
