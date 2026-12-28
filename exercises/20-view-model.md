# 练习 20 · ViewModel 与 SavedStateHandle：旋转和杀进程差在哪

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

两个 Provider 同 store、同 key、同类型，分别使用不同 Factory，第二次一定重新创建吗？

## 2. 改变条件

同一 Activity 内将 key 从用户甲改为用户乙，旧 VM 一定清理吗？

## 3. 排障与设计

搜索页应如何分配输入框、结果列表与登录凭据？

## 4. 恢复验证

只做旋转，查询词和完全没有保存的列表都还在，能证明 handle 恢复链正确吗？

[回讲义](../lessons/20-view-model.md) · 做完再看 [独立答案](../answers/20-view-model.md)
