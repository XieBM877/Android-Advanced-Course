# 练习 30 · Compose：LaunchedEffect 为什么又发请求

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

同一位置 key 为 A、A、B，之后离开再带 B 进入，正常应用每次变更，启动几次？

## 2. 改变条件

只改变 onTimeout 不想重计时，又要回调最新闭包，该怎么办？

## 3. 排障与设计

离开页面后服务器仍收到请求，如何查？

[回讲义](../lessons/30-compose-effects.md) · 做完再看 [独立答案](../answers/30-compose-effects.md)
