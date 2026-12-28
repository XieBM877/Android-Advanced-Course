# 练习 18 · 连接池与 ResponseBody：谁让连接回到可用状态

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

请求体已结束，响应仍开着，且不再尝试后续交换，callDone 条件成立吗？

## 2. 改变条件

把 maxIdleConnections 调大，能解除 Dispatcher 的每 host 等待吗？

## 3. 排障与设计

拦截器打印 body.string 后页面解析失败，怎样修复？

## 4. 释放与淘汰

HTTP/2 连接上还有另一个 Call 在用，maxIdleConnections 设为零，本次释放会直接关闭整条连接吗？

[回讲义](../lessons/18-connection.md) · 做完再看 [独立答案](../answers/18-connection.md)
