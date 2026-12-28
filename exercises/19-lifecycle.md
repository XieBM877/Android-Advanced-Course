# 练习 19 · LifecycleRegistry 与 repeatOnLifecycle：何时重新收集

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

门槛 STARTED，依次 CREATE、START、RESUME、PAUSE、RESUME、PAUSE、STOP、START，块长期挂起，启动几轮？

## 2. 改变条件

在每次 onStart 都新建 lifecycleScope.launch 包住 repeat，会自动合并吗？

## 3. 排障与设计

返回页面发两次请求，如何区分重复注册和冷流重启？

[回讲义](../lessons/19-lifecycle.md) · 做完再看 [独立答案](../answers/19-lifecycle.md)
