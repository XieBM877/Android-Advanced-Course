# 解析 48 · Retrofit suspend：返回值、线程与取消

[题面](../exercises/48-retrofit-suspend.md) · [源码与讲义](../lessons/48-retrofit-suspend.md)

## 1. 手推

前者走 await 的 HttpException，后者走 awaitResponse，得到可检查的非成功响应。两者传输层都已拿到 HTTP。

## 2. 改变条件

不能据此保证。检查解析端是否真的设置 nullable 标志，而不是只找到名为 awaitNullable 的方法。显式 Response 或无正文 Unit 更便于验证。

## 3. 排障与设计

按 owner、Job、Call、异常类型、最终 UI 提交建立记录。检查是否吞掉 CancellationException、是否切到其他长寿命 scope，以及旧结果是否仍有提交资格。取消并非网络失败提示。

## 4. 取消发生在交付前

不一定。3.0.0 默认 executor 包装器在运行时复查 delegate.isCanceled，可改为通知取消失败。这与 suspend 的 continuation 交付路径不同。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
