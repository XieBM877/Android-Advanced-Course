# 练习 22 · Fragment 与 Activity Result：页面还在，View 怎么没了

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

F1 仍在栈内，V1 已销毁，F1 字段仍强持有 V1 的 binding，框架清 mView 后 V1 能保证回收吗？

## 2. 改变条件

结果在 owner STOPPED、尚未 DESTROYED 时到达，带生命周期注册的原始结果如何处理？

## 3. 排障与设计

返回页面重复渲染，怎样区分多个注册与单次结果重复发出？

## 4. 同一字段不同页面

旧请求完成时 `_binding != null`，为什么仍可能更新错页面？

[回讲义](../lessons/22-fragment.md) · 做完再看 [独立答案](../answers/22-fragment.md)
