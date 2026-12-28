# 练习 04 · apply、let 与 lazy：谁返回谁，谁保存结果

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

`val s: String? = null`，`s?.let { 1 }` 和 `s.let { 1 }` 各返回什么？

## 2. 改变条件

去掉锁内复查，只保留 volatile 和外层检查，两个线程会怎样？

## 3. 排障与设计

如何验证首屏的卡顿是否来自委托？

[回讲义](../lessons/04-kotlin-functions.md) · 做完再看 [独立答案](../answers/04-kotlin-functions.md)
