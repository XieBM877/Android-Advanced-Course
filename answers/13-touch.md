# 解析 13 · ViewGroup：孩子为什么收到 CANCEL

[题面](../exercises/13-touch.md) · [源码与讲义](../lessons/13-touch.md)

## 1. 手推

通常不会。没有留下 TouchTarget，又不是新的 DOWN，父按无子目标处理。坐标移动到按钮内部不会自动重新开始一轮手势。

## 2. 改变条件

第二个 MOVE 触发 cancelChild，转换后送给孩子 ACTION_CANCEL，目标被摘除，不能再指望收到这一轮的 UP。

## 3. 排障与设计

记录 DOWN、CANCEL、UP 的序列及 pressed 状态。取消时撤销长按 Runnable、按压样式和指针记录，不调用 performClick。用拖动和正常轻点分别验收。

## 4. 移出边界

不能。已有手势目标可以继续收到移动，点击资格可由孩子更新；是否派发 CANCEL 要另查父拦截、系统取消等路径。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
