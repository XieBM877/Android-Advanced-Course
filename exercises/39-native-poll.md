# 练习 39 · nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

先向普通 eventfd 连续写四次 1，再开始 epoll_wait，只有这一个 fd，首次读可能得到几？

## 2. 改变条件

若观察到 epoll_pwait 而非 epoll_wait，或者某轮没有 syscall，是源码不匹配吗？

## 3. 排障与设计

输入延迟 200 ms，采样时线程在 poll，如何提出可证伪判断？

## 4. 非门铃唤醒

poll 等待期间另一个注册 fd 可读，而队列最早的普通消息还差 40 ms。此时是否必须执行这条消息？

[回讲义](../lessons/39-native-poll.md) · 做完再看 [独立答案](../answers/39-native-poll.md)
