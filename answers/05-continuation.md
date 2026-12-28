# 解析 05 · suspend：回调先到和后到为何都能继续

[题面](../exercises/05-continuation.md) · [源码与讲义](../lessons/05-continuation.md)

## 1. 手推

不会。先把值从 UNDECIDED 写入结果槽，getOrThrow 之后直接返回，未走已挂起的 delegate 分支。

## 2. 改变条件

本课的 SafeContinuation 已不在两个可接收状态，第二次 resumeWith 会抛 Already resumed。不能用 isActive 的一次普通读代替原子的一次性交付。

## 3. 排障与设计

区分一次性完成和多次进度。进度可用 callbackFlow，关闭时注销，明确缓冲和失败策略。用取消后继续触发回调的假源验证不会向已释放的页面更新。

## 4. 二次挂起

不应。read 的状态机再次返回挂起标志，其 completion 不会在这次被通知结束。直到 read 产出最终结果或失败，外层才有可恢复的输入。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
