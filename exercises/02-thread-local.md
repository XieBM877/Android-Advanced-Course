# 练习 02 · ThreadLocal：同一个 key，为什么读到别人的请求

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

同一线程，initialValue 返回 7。依次 get、set(null)、get、remove、get 的三次读值是什么？

## 2. 改变条件

把清理搬到主线程的任务完成回调，可以吗？

## 3. 排障与设计

怎样区分弱 key 残留和业务漏清理？

[回讲义](../lessons/02-thread-local.md) · 做完再看 [独立答案](../answers/02-thread-local.md)
