# 解析 02 · ThreadLocal：同一个 key，为什么读到别人的请求

[题面](../exercises/02-thread-local.md) · [源码与讲义](../lessons/02-thread-local.md)

## 1. 手推

7、null、7。第二次命中非空 Entry，只有 remove 后的第三次重新初始化。前提是没有别的写入。

## 2. 改变条件

不行。remove 先用当前 Thread 定位表，清除的是主线程同一 key 的绑定。必须在执行任务的线程用 finally 清理，或不使用这种隐式状态。

## 3. 排障与设计

检查 heap 引用链中 Entry 的 referent 是否为空、value 是否还连着页面，再检查 key 是否被静态持有。即使 referent 未空也可能跨请求污染；用单 worker 测试做行为验证。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
