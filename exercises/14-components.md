# 练习 14 · Service、BroadcastReceiver、ContentProvider：谁在主线程

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

已有 Service 连续收到两个正常启动命令，第一次执行慢查询，第二次为何晚到？

## 2. 改变条件

把 Provider 放到独立进程后，主线程同步 query 就一定流畅了吗？

## 3. 排障与设计

接收广播后要在有网络时可靠同步，怎么分工？

## 4. 交接失败

goAsync 返回后线程池同步拒绝，worker 的 finally 能及时 finish 吗？

[回讲义](../lessons/14-components.md) · 做完再看 [独立答案](../answers/14-components.md)
