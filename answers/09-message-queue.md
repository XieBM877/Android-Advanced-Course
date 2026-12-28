# 解析 09 · MessageQueue 与 Choreographer：到点为何还不跑

[题面](../exercises/09-message-queue.md) · [源码与讲义](../lessons/09-message-queue.md)

## 1. 手推

先 S0，因为此时队头不是 barrier；再 A，因为移走 S0 后头部屏障触发扫描。S1 仍被挡住。

## 2. 改变条件

不会。屏障只在 next 选消息时起作用。已运行的回调需要先返回，长耗时不会靠置异步标记消失。

## 3. 排障与设计

记录预期帧时刻、doFrame 开始、各阶段起止，比较开始前延迟和 traversal 自身时长。前者追前一段主线程工作和调度，后者再拆 measure/layout/draw，必要时另看渲染线程。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
