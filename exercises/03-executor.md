# 练习 03 · ThreadPoolExecutor：排队、拒绝与消失的异常

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

core=1、max=3、队列容量 2，六个任务提交时都不会结束。默认策略下哪个先被拒绝？

## 2. 改变条件

用 CallerRunsPolicy 替换默认策略，提交者是 UI 线程，池仍运行且饱和，会怎样？

## 3. 排障与设计

submit 后日志只有“已提交”，怎样判断任务是失败、取消还是未启动？

## 4. 静默丢弃

单 worker 已被闸门占住，唯一队列槽也满。DiscardPolicy 下 submit(D) 已返回。释放闸门以后 D 一定完成吗？

[回讲义](../lessons/03-executor.md) · 做完再看 [独立答案](../answers/03-executor.md)
