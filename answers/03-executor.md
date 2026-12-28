# 解析 03 · ThreadPoolExecutor：排队、拒绝与消失的异常

[题面](../exercises/03-executor.md) · [源码与讲义](../lessons/03-executor.md)

## 1. 手推

A 建 worker，B、C 排队，D、E 各自增加 worker，F 被拒绝。前提是线程创建成功、池运行中且没有其他任务；别直接用最大线程数当容量。

## 2. 改变条件

拒绝处理器会在调用线程直接执行任务，UI 可能卡住。这是反压，不是自动异步；池已 shutdown 时该策略不会执行该任务。

## 3. 排障与设计

分别记录提交拒绝、任务入口和 finally，保留 Future，在后台带超时 get，区分 ExecutionException.cause、CancellationException、TimeoutException。超时只表示还没拿到结果，不能推断未启动。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
