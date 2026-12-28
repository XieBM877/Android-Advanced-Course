# 练习 16 · Interceptor：为什么请求与响应的日志是反序

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

A 包 B，B 直接返回带 body 的本地 Response，后面还有 C。A 的 finally 和 C 会跑吗？

## 2. 改变条件

把相同短路逻辑移成网络拦截器，在真实 Exchange 中会怎样？

## 3. 排障与设计

怎样分别量一次业务调用和每一跳网络的耗时？

[回讲义](../lessons/16-interceptors.md) · 做完再看 [独立答案](../answers/16-interceptors.md)
