# 练习 44 · Binder native 与驱动：请求怎样等到 reply

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

从发送方向看 BC_TRANSACTION 和 BR_TRANSACTION 分别是谁发给谁？

## 2. 改变条件

把业务锁换成可重入锁就可以持锁调用远端吗？

## 3. 排障与设计

同步调用长达 300 ms，怎样区分线程池排队与服务代码慢？

[回讲义](../lessons/44-binder-driver.md) · 做完再看 [独立答案](../answers/44-binder-driver.md)
