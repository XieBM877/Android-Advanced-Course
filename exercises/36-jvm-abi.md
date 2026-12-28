# 练习 36 · Java 反射与 Kotlin 字节码：泛型去哪了

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

只读 suspend 方法的 getReturnType，能取得 List 的元素类型吗？

## 2. 改变条件

把挂起调用改成直接尾返回，状态机一定仍存在吗？

## 3. 排障与设计

只有 release 解析接口失败，应先看哪里？

## 4. 类型走向

解析 Continuation 的 `? super List<String>` 若只看上界，和读取下界分别能拿到什么？

[回讲义](../lessons/36-jvm-abi.md) · 做完再看 [独立答案](../answers/36-jvm-abi.md)
