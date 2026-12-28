# 练习 08 · Handler：post 到底把什么交给了谁

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

同一 Handler 先 post R，再发普通消息 M。无屏障、同一发送者、同到期时间、Callback 返回 true，记录哪些入口？

## 2. 改变条件

在后台直接调用 handler.dispatchMessage(m)，会自动回主线程吗？

## 3. 排障与设计

页面退出后仍被延迟任务引用，WeakReference 是否足够？

## 4. 消息身份

H1 和 H2 绑同一 Looper，分别 post 同一个 R。H1 在两条消息出队前调用 removeCallbacks(R)，会清掉几条？

[回讲义](../lessons/08-handler.md) · 做完再看 [独立答案](../answers/08-handler.md)
