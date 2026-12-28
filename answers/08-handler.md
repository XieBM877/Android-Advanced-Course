# 解析 08 · Handler：post 到底把什么交给了谁

[题面](../exercises/08-handler.md) · [源码与讲义](../lessons/08-handler.md)

## 1. 手推

正常按入队顺序先 R.run，再由构造 Callback 处理 M。R 自带 callback，不走构造 Callback；M 被 true 消费，不再走覆写的 handleMessage。

## 2. 改变条件

不会。它只是调用分发方法，没有 enqueue/next 交接，回调在当前线程。应通过绑定主 Looper 的 Handler 投递。

## 3. 排障与设计

先看 queue → msg → callback/target → 页面整条引用链。弱化一个字段不处理其他强引用。按生命周期移除同实例任务，避免捕获旧 View，再用 heap 和退出后的日志验证。

## 4. 消息身份

只会匹配目标为 H1 的那条。队列共享并不会把 target 条件消掉；若已出队，连 H1 那条也不能靠移除来中断。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
