# 练习 11 · ActivityThread：从进程绑定到 Activity.onCreate

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

正常冷启动、同进程、清单 Provider 要安装，Application 构造、Provider.onCreate、Application.onCreate 如何排序？

## 2. 改变条件

旋转后一定再执行 Application.onCreate 吗？

## 3. 排障与设计

怀疑某个初始化器拖慢了首屏，怎样验证？

## 4. 初始化时机

将读取 Intent 的属性改成 by lazy，但在 init 中打印它，可以确保在 attach 后执行吗？

[回讲义](../lessons/11-activity.md) · 做完再看 [独立答案](../answers/11-activity.md)
