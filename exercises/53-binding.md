# 练习 53 · View Binding 与 Data Binding：生成代码与重新绑定

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

只在 View Binding 的 Model 改标题，界面一定刷新吗？

## 2. 改变条件

Data Binding 已经 pending 时同一帧又来两次更新，会再排两个帧回调吗？

## 3. 排障与设计

横竖屏切换后 bind 失败，先看什么？

## 4. 已预约却没执行

回调开始时 pending 已清零，恰好 root 已从窗口分离，可以断言 executeBindings 成功了吗？

[回讲义](../lessons/53-binding.md) · 做完再看 [独立答案](../answers/53-binding.md)
