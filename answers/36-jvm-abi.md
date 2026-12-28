# 解析 36 · Java 反射与 Kotlin 字节码：泛型去哪了

[题面](../exercises/36-jvm-abi.md) · [源码与讲义](../lessons/36-jvm-abi.md)

## 1. 手推

不能。JVM 返回载体通常是 Object。应读末尾 Continuation 的泛型参数，再拆参数化 List；还需确认 Signature 在产物中存在。

## 2. 改变条件

不一定。若无需恢复后做任何事，可能直接转交调用方 continuation。比较同编译器生成的两段字节码再判断。

## 3. 排障与设计

对同一接口比较 release 与 debug 的 Signature、注解、类型是否被移除及 consumer rules。把失败缩成一个真实压缩测试，不用全局 keep 掩盖根因。

## 4. 类型走向

上界为 Object，不能恢复业务列表；下界才是参数化的 List<String>，继续向内才能拿到 String。这个结论取决于 super 通配符，不适用于所有 Type。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
