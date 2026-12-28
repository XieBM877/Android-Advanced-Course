# 解析 15 · RealCall 与 Dispatcher：第六个请求去哪了

[题面](../exercises/15-real-call.md) · [源码与讲义](../lessons/15-real-call.md)

## 1. 手推

跳过已达 host 上限的 A2，选 C1 后全局满。前提是普通异步请求、共享 Dispatcher，现有两个尚未完成。

## 2. 改变条件

不会通过同一个 ready 晋升检查。同步调用登记到 runningSyncCalls 并在调用线程走链，但其他资源限制仍可能让它等待。

## 3. 排障与设计

给同一 Call 记录创建、入队、进入应用拦截器、连接事件、首字节、body 完成和回调结束。对照 queued/running 与 executor 负载，区别本地排队、网络阶段和解析。不要把差额全判给 DNS。

## 4. 执行器拒绝

不必。在 4.10.0 的 executeOn 拒绝分支，提交执行器的线程直接通知失败并清理 running。此时还没有进入网络链。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
