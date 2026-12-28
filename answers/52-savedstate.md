# 解析 52 · SavedStateRegistry、Activity Result 与 Lifecycle 测试

[题面](../exercises/52-savedstate.md) · [源码与讲义](../lessons/52-savedstate.md)

## 1. 手推

第一次成功时已从 restoredState 删除 K，第二次通常为空。若恢复尚未完成，先失败于 isRestored 检查而非得到空。

## 2. 改变条件

不能。还缺保存、序列化、传递与安装快照等步骤，也没模拟真实进程消失。要分别验证状态机和宿主恢复协议。

## 3. 排障与设计

记录注册 key、owner 实例与 launch 标记，用固定顺序在重建前后注册，分别在 STOP 与 START 投结果。核对由谁消费一次，避免把旧 binding 更新当成成功展示。

## 4. 二次保存

这条路径不会。消费已删掉恢复区中的 K，保存复制时没有旧值，又没有提供者重写。若从未消费，则旧值反而可能传递到下一轮。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
