# 练习 57 · RemoteMediator：网络页与本地事实怎样一致

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

只提交了 C2，C1 返回的内容未提交，恢复后按 C2 请求会怎样？

## 2. 改变条件

上游某页为空却返回有效新游标，能一律报告分页结束吗？

## 3. 排障与设计

旧 APPEND 在新 REFRESH 成功后才到，怎么防混页？

## 4. 排队时的 false

初始化要求先刷新，追加需求已被登记但未启动。刷新后来返回 endOfPaginationReached=true，还必须发原来的 APPEND 吗？

[回讲义](../lessons/57-mediator.md) · 做完再看 [独立答案](../answers/57-mediator.md)
