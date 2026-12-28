# 练习 48 · Retrofit suspend：返回值、线程与取消

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

服务器返回 404，普通 suspend User 和 suspend Response<User> 有什么差别？

## 2. 改变条件

仅把返回类型写成 User? 就能保证本版对 204 安全吗？

## 3. 排障与设计

页面关闭后仍显示网络错误，怎样排查？

## 4. 取消发生在交付前

普通 Call 使用自定义 executor。解析已完成、交付 Runnable 仍在等待，随后取消并放行，一定收到 onResponse 吗？

[回讲义](../lessons/48-retrofit-suspend.md) · 做完再看 [独立答案](../answers/48-retrofit-suspend.md)
