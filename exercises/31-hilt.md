# 练习 31 · Hilt 与 AndroidX：Factory 在哪里接手创建

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

同 store、同 key 的兼容 VM 已存在，Hilt 的 create 是否还应执行？

## 2. 改变条件

两个 VM 各自注入同一类型的 ViewModelScoped 依赖，必须是同一对象吗？

## 3. 排障与设计

Hilt VM 错走默认构造器并报错，如何定位？

## 4. 辅助注入

同 owner、同 key、类型兼容的 VM 已存在，只更换 assisted 创建回调的参数，是否会更新 VM？

[回讲义](../lessons/31-hilt.md) · 做完再看 [独立答案](../answers/31-hilt.md)
