# 练习 52 · SavedStateRegistry、Activity Result 与 Lifecycle 测试

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

同一份恢复数据 K，先后消费两次，第二次会怎样？

## 2. 改变条件

只把 TestLifecycleOwner 推到 DESTROYED 再新建一个，能证明进程恢复吗？

## 3. 排障与设计

A 页返回时结果偶发丢失，怎样验证 key 是否稳定？

[回讲义](../lessons/52-savedstate.md) · 做完再看 [独立答案](../answers/52-savedstate.md)
