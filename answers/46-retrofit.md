# 解析 46 · Retrofit 动态代理：接口如何变成可执行方法

[题面](../exercises/46-retrofit.md) · [源码与讲义](../lessons/46-retrofit.md)

## 1. 手推

缓存属于 Retrofit，Method 相同通常解析一次。HttpServiceMethod.invoke 每次建新的 Retrofit Call，共两次；底层 okhttp3.Call 是否已创建还取决于何时访问 request 或执行。

## 2. 改变条件

等待者可能抢在解析者之前进入占位锁，读到的仍是占位对象而非完成结果。先持锁再发布使看到该占位的其他线程只能等持有者结束。

## 3. 排障与设计

测 create、调用方法得到 Call、构建 request、执行到首字节四段；用同一方法重复调用和本地短路响应对照。若 eager 把成本挪到 create，应比较总启动而非仅看请求日志。

## 4. 继承接口

结构检查会走父接口，但本版 eager 解析枚举的是 Child.getDeclaredMethods。继承但未重写的方法不一定已解析。测试应把创建代理和首次调用分开断言。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
