# 解析 22 · Fragment 与 Activity Result：页面还在，View 怎么没了

[题面](../exercises/22-fragment.md) · [源码与讲义](../lessons/22-fragment.md)

## 1. 手推

不能。F1 → binding → V1 仍可达。必须在 View 结束时清理自己拥有的字段，并检查外部 listener 或 adapter 的引用。

## 2. 改变条件

当前 callback 已移除，doDispatch 可把结果按 key 保存，下一次 START 在仍有效的注册下解析交付。不能推广为销毁后任意 key 都永久保留。

## 3. 排障与设计

记录每轮 View owner、注册 ID、原始结果 ID、状态版本与 render 次数。一个结果对应多个存活的旧注册时先修 owner；若源头已多次发出，再修业务去重。

## 4. 同一字段不同页面

旧 View 可能已经销毁，而同一个 Fragment 字段已指向新 View。用请求参数和版本核验结果归属，按当前 View 的 owner 观察并清理旧引用。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
