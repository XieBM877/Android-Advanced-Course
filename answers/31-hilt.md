# 解析 31 · Hilt 与 AndroidX：Factory 在哪里接手创建

[题面](../exercises/31-hilt.md) · [源码与讲义](../lessons/31-hilt.md)

## 1. 手推

通常不会。AndroidX 已命中，最多走适用的重新查询钩子；不需要新建 ViewModelComponent。不能仅按页面重组次数推断构造次数。

## 2. 改变条件

不是。作用域是各自的 ViewModelComponent。每个组件内部可共享，但不同 VM 不应据此假设相同身份。

## 3. 排障与设计

先核对 owner 和真正使用的 Factory，是否手工覆盖了默认 Factory；再检查 modelClass 是否进入 Hilt key 表和生成映射，最后检查 extras 与 assisted 参数。分开验证路由失败与依赖构造失败。

## 4. 辅助注入

不会以此强制重新创建。先发生 store 命中，Factory 甚至可能不被调用。把变化建模成输入事件，或按真实所有权切换 store 或 key。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
