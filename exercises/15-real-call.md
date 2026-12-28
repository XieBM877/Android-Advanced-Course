# 练习 15 · RealCall 与 Dispatcher：第六个请求去哪了

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

全局 3、每 host 1，A1、B1 运行中，ready 依次 A2、C1，接下来谁能运行？

## 2. 改变条件

第六个改为在另一个 worker 上 execute，仍被每 host 的异步上限挡住吗？

## 3. 排障与设计

客户端记录总耗时 5 秒，服务端仅 100 ms，如何拆账？

[回讲义](../lessons/15-real-call.md) · 做完再看 [独立答案](../answers/15-real-call.md)
