# 解析 23 · Navigation：同一目的地为何有两个 ViewModel

[题面](../exercises/23-navigation.md) · [源码与讲义](../lessons/23-navigation.md)

## 1. 手推

两个 A 的 entry.id 通常不同，store 因而不同，即便 key 相同也不共享。若实际用的是 Activity 作为 owner，结论不同。

## 2. 改变条件

不应只因弹出子页面而清除。父图 entry 仍在时，共享 store 仍由它持有。要看父图是否也被弹出、是否保存以及转场状态。

## 3. 排障与设计

先查是否正确 save/restore 了同一栈，再查 UI 位置本身是否参与可保存状态，最后确认列表数据和稳定 key 已就绪。记录 entry 变化与恢复时机，不把所有问题归咎于 VM。

## 4. 包装与身份

不一定。复制构造继续使用原 id 和 store provider；如果条目仍在，同一个 store 可直接返回旧 VM。新的 arguments 不保证旧 VM 的构造参数被重放。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
