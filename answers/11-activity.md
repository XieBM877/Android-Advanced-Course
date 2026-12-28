# 解析 11 · ActivityThread：从进程绑定到 Activity.onCreate

[题面](../exercises/11-activity.md) · [源码与讲义](../lessons/11-activity.md)

## 1. 手推

Application 对象先创建，以它为上下文安装 Provider 并触发其 onCreate，然后才调用 Application.onCreate。题设排除了延迟安装和受限模式。

## 2. 改变条件

不一定。若进程仍在，通常只重建页面；若应用自行处理配置，页面也可能未重建。检查 PID 与实例标识而非只数 onCreate 日志。

## 3. 排障与设计

分别量 Provider 安装、Application 回调、Activity 创建和首次 traversal，用相同冷启动条件做禁用该初始化器的对照。仅缩短 Activity.onCreate 不足以证明优化了整个启动。

## 4. 初始化时机

不能。委托在首次读取时执行，init 仍是构造阶段。应查第一个读点，移到框架已完成装配的生命周期入口。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
