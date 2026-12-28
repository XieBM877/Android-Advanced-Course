# 46 · Retrofit 动态代理：接口如何变成可执行方法

← [18 连接池与 ResponseBody：谁让连接回到可用状态](18-connection.md) · [内容目录](../CONTENTS.md) · [47 Retrofit 的 Converter、CallAdapter 与 OkHttpCall](47-retrofit-call.md) →

> **本课目标**：从 Method、泛型和注解追到并发缓存的初始化协议。在仓库根目录运行 `python3 tools/study.py show 46` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

接口里只有 `@GET` 和方法签名，没有实现类，谁执行请求？Retrofit 3.0.0 干了两件不同的事：**把方法声明编成可复用的执行计划，每次调用再把实参填进去**。缓存的是前者，不是响应，也不是已经执行过的 Call。

> **源码范围**：Retrofit 3.0.0。

## 先走调用链

```text
Retrofit.create(Api.class) → validateServiceInterface → Proxy.newProxyInstance
首次调用：InvocationHandler.invoke → loadServiceMethod → ServiceMethod.parseAnnotations → RequestFactory + HttpServiceMethod
每次业务调用：命中已解析模型 → invoke(proxy,args) → 新 OkHttpCall → adapt
```

```mermaid
sequenceDiagram
    participant A as 调用者
    participant B as 代理
    participant C as 方法缓存
    participant D as 解析器
    participant E as 方法模型
    A->>B: api.user 传入 7
    B->>C: 以 Method 查找
    C->>D: 未命中者占位并解析
    D-->>C: 发布 ServiceMethod
    B->>E: invoke 填入实参 7
    E-->>A: 返回本次 Call
    A->>B: 同方法传入 8，复用模型而非结果
```

## 对着源码推演

教学接口：

```kotlin
interface Users {
    @GET("users/{id}") fun user(@Path("id") id: Long): retrofit2.Call<User>
    @GET("users/{id}") suspend fun load(@Path("id") id: Long): User
}
```

Java 入口 `retrofit.create(Users.class)` 和 Kotlin `create(Users::class.java)` 传的都是 Class。默认懒解析的普通返回路径下，拿到代理不代表已解析每个方法；调用返回 Call 的方法也不代表已经发包。开启 `validateEagerly` 可把适用方法的声明错误前移到创建期，代价是启动时间。它不可能替未来的运行时实参做非空保证。

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:157-164`

```java
// 导读：JDK 代理把服务接口方法交给 InvocationHandler。这里使用接口自己的 ClassLoader。
public <T> T create(final Class<T> service) {
  validateServiceInterface(service);
  return (T)
      Proxy.newProxyInstance(
          service.getClassLoader(),
          new Class<?>[] {service},
          new InvocationHandler() {
            private final Object[] emptyArgs = new Object[0];
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:170-177`

```java
// 导读：Object 方法和受支持的默认方法不当作 HTTP 声明。最后一行先查方法模型，再执行它。
if (method.getDeclaringClass() == Object.class) {
  return method.invoke(this, args);
}
args = args != null ? args : emptyArgs;
Reflection reflection = Platform.reflection;
return reflection.isDefaultMethod(method)
    ? reflection.invokeDefaultMethod(method, service, proxy, args)
    : loadServiceMethod(service, method).invoke(proxy, args);
```

### 同时第一次调用，为什么不用整张缓存做锁？

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:214-222`

```java
// 导读：缓存值有三种含义：空、解析占位锁、已完成的 ServiceMethod。命中读不需等待其他方法解析。
ServiceMethod<?> loadServiceMethod(Class<?> service, Method method) {
  while (true) {
    // Note: Once we are minSdk 24 this whole method can be replaced by computeIfAbsent.
    Object lookup = serviceMethodCache.get(method);

    if (lookup instanceof ServiceMethod<?>) {
      // Happy path: method is already parsed into the model.
      return (ServiceMethod<?>) lookup;
    }
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:227-242`

```java
// 导读：先锁住新占位对象，再把它交给 putIfAbsent。若已有人占位，本线程不能重复充当初始化者。
Object lock = new Object();
synchronized (lock) {
  lookup = serviceMethodCache.putIfAbsent(method, lock);
  if (lookup == null) {
    // On successful lock insertion, perform the work and update the map before releasing.
    // Other threads may be waiting on lock now and will expect the parsed model.
    ServiceMethod<Object> result;
    try {
      result = ServiceMethod.parseAnnotations(this, service, method);
    } catch (Throwable e) {
      // Remove the lock on failure. Any other locked threads will retry as a result.
      serviceMethodCache.remove(method);
      throw e;
    }
    serviceMethodCache.put(method, result);
    return result;
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:254-260`

```java
// 导读：看见占位的线程等锁后重新读表，前一轮失败清空时重试。不要直接把占位对象强转为方法模型。
synchronized (lookup) {
  Object result = serviceMethodCache.get(method);
  if (result == null) {
    // The other thread failed its parsing. We will retry (and probably also fail).
    continue;
  }
  return (ServiceMethod<?>) result;
```

假设 A、B 同时请求 user，C 请求 orders。A 发布占位锁 X 并在 X 内解析；B 等待这个方法；C 不必等 user 的完整反射过程。若把 synchronized 放到发布之后，B 可能先拿到 X，此时表里仍是未完成的占位，协议就不成立了。A 解析失败会移除条目而非缓存半成品。这个例子解释了第 34 课的短表操作与独立初始化锁。不同版本的缓存策略不能套用，本课只讨论上述 3.0.0 源码。

**源码 · retrofit:3.0.0**　`rt!retrofit2/ServiceMethod.java:25-33`

```java
// 导读：请求声明先被解析，未解决的类型变量或通配符会破坏响应类型建模。不是运行时根据 JSON 猜目标类型。
static <T> ServiceMethod<T> parseAnnotations(Retrofit retrofit, Class<?> service, Method method) {
  RequestFactory requestFactory = RequestFactory.parseAnnotations(retrofit, service, method);

  Type returnType = method.getGenericReturnType();
  if (Utils.hasUnresolvableType(returnType)) {
    throw methodError(
        method,
        "Method return type must not include a type variable or wildcard: %s",
        returnType);
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/HttpServiceMethod.java:156-161`

```java
// 导读：同一个模型每次 invoke 都会 new 一份 Retrofit OkHttpCall，构造和真正执行仍分离。
@Override
final @Nullable ReturnT invoke(Object instance, Object[] args) {
  Call<ResponseT> call =
      new OkHttpCall<>(requestFactory, instance, args, callFactory, responseConverter);
  return adapt(call, args);
}
```

当 `user(7)` 和 `user(8)` 命中同一缓存时，URL 不会互相覆盖，因为 requestFactory 保存如何绑定参数，实例实参属于每次调用。缓存作用域还取决于 Retrofit 实例；每个页面重新 build 会使缓存分裂。下一课继续看模型怎样指挥两种工厂。

### 为什么已经开了 validateEagerly，某个接口错误还是到第一次调用才爆？

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:190-200`

```java
// 导读：接口层级里声明了类型参数，会在结构校验时被拒绝。这里显式把父接口也加入检查，不能与下面的方法枚举混淆。
  Class<?> candidate = check.removeFirst();
  if (candidate.getTypeParameters().length != 0) {
    StringBuilder message =
        new StringBuilder("Type parameters are unsupported on ").append(candidate.getName());
    if (candidate != service) {
      message.append(" which is an interface of ").append(service.getName());
    }
    throw new IllegalArgumentException(message.toString());
  }
  Collections.addAll(check, candidate.getInterfaces());
}
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:202-210`

```java
// 导读：3.0.0 的 eager 遍历使用 getDeclaredMethods，并过滤 default、static、synthetic 方法。它不是对所有可继承方法和所有实参做预执行。
if (validateEagerly) {
  Reflection reflection = Platform.reflection;
  for (Method method : service.getDeclaredMethods()) {
    if (!reflection.isDefaultMethod(method)
        && !Modifier.isStatic(method.getModifiers())
        && !method.isSynthetic()) {
      loadServiceMethod(service, method);
    }
  }
```

设 `Base` 声明了一个缺少 HTTP 方法注解的抽象方法，`Child` 只继承它，没有重写，两个接口自身都没有类型参数。构建 Child 代理时，前一段会看 Base 是否声明类型参数；后一段却只枚举 Child 自己声明的方法。若没有其他路径预解析，直到使用继承方法才会在代理入口解析它并发现错误。

[Retrofit 实验](../labs/RetrofitLab.kt) 对照同一个错误方法：直接创建 Base 的 eager 代理、创建 Child 的 eager 代理、实际调用继承方法。三个观测点比“打开 eager 后启动没报错”更有区分力。真实项目还应在压缩后的构建里验证关键端点和反射元数据。

## 设计模式与取舍

JDK 动态代理负责截获，ServiceMethod 是预解析的命令模板；占位把昂贵解析的互斥粒度限制在单一方法。收益是热调用轻，代价是首调抖动和泛型元数据依赖。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 代理分派、解析、执行分别定位。 |
| OCP | 新增接口方法不必写代理实现类。 |
| LSP | 代理需保留 Object 和 default 方法语义。 |
| ISP | 服务接口按业务拆，不让每个调用方拿所有端点。 |
| DIP | 业务注入 Users 接口，测试不依赖反射。 |
| LoD | 不要让页面感知内部 Method 缓存。 |

## 易混点与验证

- **方法模型与请求缓存**：相同 Method 命中不代表相同 URL，更不代表复用 HTTP 响应。
- **反射与生成代码**：此路径使用 JDK Proxy，和 Room 编译期生成 DAO 不是一回事。
- **验证**：运行 [Retrofit 实验](../labs/README.md)，连续两次传不同 ID，比较 Converter 工厂查询次数、转换次数和拦截器捕获的 URL；再分别测试 eager 和懒解析。

[闭卷练习 46](../exercises/46-retrofit.md) · ← [18 连接池与 ResponseBody：谁让连接回到可用状态](18-connection.md) · [内容目录](../CONTENTS.md) · [47 Retrofit 的 Converter、CallAdapter 与 OkHttpCall](47-retrofit-call.md) →
