# 解析 39 · nativePollOnce 到 Linux：主线程睡在哪，谁把它叫醒

[题面](../exercises/39-native-poll.md) · [源码与讲义](../lessons/39-native-poll.md)

## 1. 手推

无其他读者且写均成功时得到 4。fd 早已可读，等待不必等下一次写；read 消费累计值，并不代表只存在一条 Java 消息。

## 2. 改变条件

不一定。bionic 的 epoll_wait 包装可转到 epoll_pwait；libutils 又有零超时且无附加请求时的快速路径。先看版本、参数和 flag。

## 3. 排障与设计

把输入到达、唤醒、被调度、dispatch 起止和呈现放在同一轴。若 wake 很早但迟迟未 Running，查调度与 CPU；若更早的回调占满主线程，事后 poll 只是恢复空闲。只有候选确已到期且可投递仍未被唤醒时才优先查通知协议。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
