# 练习 51 · App Startup、AppCompat 与 Core KTX：启动隐形成本

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

两个初始化器共用依赖 D，同一初始化器管理对象中首次均成功，D 应执行几次？

## 2. 改变条件

删掉 D 的 manifest 入口而保留 A 对 D 的依赖，D 一定延迟了吗？

## 3. 排障与设计

换肤后控件类型不符，为什么要看 Factory2？

## 4. 两张表

Initializer B 不在 manifest 直接发现的集合里，isEagerlyInitialized(B) 为 false。能否证明 B.create 从未运行？

[回讲义](../lessons/51-startup.md) · 做完再看 [独立答案](../answers/51-startup.md)
