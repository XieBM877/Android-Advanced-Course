# 练习 24 · RecyclerView：复用的到底是什么

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

两个普通异步 diff 代号 4、5，5 已提交，4 完成后会怎样？

## 2. 改变条件

原地修改 list[0] 再提交原 list，换成只复制外层 List 就万无一失吗？

## 3. 排障与设计

滚动后某行偶尔显示别人的选中状态，怎样定位？

## 4. 复用计数

滚动回来没有触发 onCreateViewHolder，能否断言本轮也没有 onBindViewHolder？

[回讲义](../lessons/24-recycler.md) · 做完再看 [独立答案](../answers/24-recycler.md)
