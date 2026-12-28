# 48 · Retrofit suspend：返回值、线程与取消

← [47 Retrofit 的 Converter、CallAdapter 与 OkHttpCall](47-retrofit-call.md) · [内容目录](../CONTENTS.md) · [49 Okio、DNS 与 TLS：首字节花在哪](49-okio.md) →

> **本课目标**：区分 T、Response、Unit、空体与回调调度。在仓库根目录运行 `python3 tools/study.py show 48` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

把 Java `Call<User>` 改成 Kotlin `suspend fun user(): User`，原来 onResponse 收到的 404 为什么进了 catch？HTTP 没变，变的是谁解释 Response、如何恢复调用者。

> **源码范围**：Retrofit 3.0.0。

## 先走调用链

```text
RequestFactory 识别末尾 Continuation → HttpServiceMethod 取泛型下界 → 构造适配类型
SuspendForBody 或 SuspendForResponse → KotlinExtensions.await 或 awaitResponse → enqueue
OkHttp worker → parseResponse → 恢复 continuation ⇢ 调用方 dispatcher；取消反向传给 Call.cancel
```

```mermaid
sequenceDiagram
    participant A as 调用协程
    participant B as Retrofit
    participant C as Continuation
    participant D as OkHttp
    participant E as Retrofit OkHttpCall
    A->>B: 调用 suspend 方法
    B->>C: 注册取消处理器
    B->>E: enqueue 注册适配回调
    E->>D: 委托底层 Call
    D-->>E: 收到原始 HTTP 响应
    E->>E: parseResponse 按状态决定是否转换正文
    E-->>B: 通知类型化 Response 或失败
    B-->>C: 按签名恢复值或异常
    C-->>A: 按原上下文恢复
```

## 对着源码推演

**源码 · retrofit:3.0.0**　`rt!retrofit2/HttpServiceMethod.java:46-54`

```java
// 导读：从 continuation 的参数类型识别用户是否明确索要 Retrofit Response，注意不是 okhttp3.Response。
if (isKotlinSuspendFunction) {
  Type[] parameterTypes = method.getGenericParameterTypes();
  Type responseType =
      Utils.getParameterLowerBound(
          0, (ParameterizedType) parameterTypes[parameterTypes.length - 1]);
  if (getRawType(responseType) == Response.class && responseType instanceof ParameterizedType) {
    // Unwrap the actual body type from Response<T>.
    responseType = Utils.getParameterUpperBound(0, (ParameterizedType) responseType);
    continuationWantsResponse = true;
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/HttpServiceMethod.java:71-74`

```java
// 导读：挂起接口加入跳过普通回调 executor 的标记。不能把 Java Callback 的线程约定直接套给 suspend。
  adapterType = new Utils.ParameterizedTypeImpl(null, Call.class, responseType);
  annotations = SkipCallbackExecutorImpl.ensurePresent(annotations);
} else {
  adapterType = method.getGenericReturnType();
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/DefaultCallAdapterFactory.java:45-50`

```java
// 导读：默认 Call 适配器读取这个标记；executor 为空不代表要在 UI 线程发网络。
final Type responseType = Utils.getParameterUpperBound(0, (ParameterizedType) returnType);

final Executor executor =
    Utils.isAnnotationPresent(annotations, SkipCallbackExecutor.class)
        ? null
        : callbackExecutor;
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/KotlinExtensions.kt:31-40`

```kotlin
// 导读：await 在真正 enqueue 前注册取消关系。拿到 2xx 还要判断 body 是否满足返回约定。
suspend fun <T : Any> Call<T>.await(): T {
  return suspendCancellableCoroutine { continuation ->
    continuation.invokeOnCancellation {
      cancel()
    }
    enqueue(object : Callback<T> {
      override fun onResponse(call: Call<T>, response: Response<T>) {
        if (response.isSuccessful) {
          val body = response.body()
          if (body == null) {
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/KotlinExtensions.kt:48-54`

```kotlin
// 导读：非空 body 交付值，非成功 HTTP 恢复成 HttpException。与传输异常不是一类。
    continuation.resumeWithException(e)
  } else {
    continuation.resume(body)
  }
} else {
  continuation.resumeWithException(HttpException(response))
}
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/KotlinExtensions.kt:92-100`

```kotlin
// 导读：索要 Response 时，即便 HTTP 非成功，仍可由调用者查看 code、header 和 errorBody。
suspend fun <T> Call<T>.awaitResponse(): Response<T> {
  return suspendCancellableCoroutine { continuation ->
    continuation.invokeOnCancellation {
      cancel()
    }
    enqueue(object : Callback<T> {
      override fun onResponse(call: Call<T>, response: Response<T>) {
        continuation.resume(response)
      }
```

| 声明 | HTTP 404 | HTTP 204 |
|---|---|---|
| `suspend …: User` | HttpException | 非空结果缺失，进入空体异常分支 |
| `suspend …: Response<User>` | 返回非成功 Response | 成功 Response，body 为 null |
| `suspend …: Unit` | 仍按 HTTP 错误处理 | 对无正文成功有专门处理 |

发生 DNS 失败时三者都拿不到正常 HTTP Response。不要把 `Response<T>` 看成自动捕获一切错误。3.0.0 的 `HttpServiceMethod.java:41` 把 continuationBodyNullable 初始化为 false，这份解析实现没有可靠地把 Kotlin `T?` 注解推到该分支；不能仅凭看到 `awaitNullable` 方法就断言接口写问号一定解决 204。无正文优先显式建模，实测你的版本。

**源码 · retrofit:3.0.0**　`rt!retrofit2/HttpServiceMethod.java:245-253`

```java
// 导读：Unit、可空与普通三条调用点并存，分支存在和实际能否命中不同。
try {
  if (isUnit) {
    //noinspection unchecked Checked by isUnit
    return KotlinExtensions.awaitUnit((Call<Unit>) call, (Continuation<Unit>) continuation);
  } else if (isNullable) {
    return KotlinExtensions.awaitNullable(call, continuation);
  } else {
    return KotlinExtensions.await(call, continuation);
  }
```

**线程推演**：主线程调用 suspend 并非每一步都在 IO。反射解析、部分实参构造可先在调用线程发生；普通异步传输与响应解析通常在 OkHttp 执行链，恢复之后按原协程上下文继续。若取消在解析时发生，同步 CPU 解析不会因为取消标记瞬时停止。`catch(Throwable)` 包住所有失败再显示 Toast 还会吞掉页面取消，应优先保留 CancellationException，区分 HttpException、IOException 和协议错误。

### 普通 Callback 的线程切换发生在解析之前还是之后？

**源码 · retrofit:3.0.0**　`rt!retrofit2/DefaultCallAdapterFactory.java:78-91`

```java
// 导读：走 ExecutorCallbackCall 时，收到的已经是类型化 Response。这里才把用户通知交给 executor，并在真正执行前复查取消。
delegate.enqueue(
    new Callback<T>() {
      @Override
      public void onResponse(Call<T> call, final Response<T> response) {
        callbackExecutor.execute(
            () -> {
              if (delegate.isCanceled()) {
                // Emulate OkHttp's behavior of throwing/delivering an IOException on
                // cancellation.
                callback.onFailure(ExecutorCallbackCall.this, new IOException("Canceled"));
              } else {
                callback.onResponse(ExecutorCallbackCall.this, response);
              }
            });
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/RequestFactory.java:350-361`

```java
// 导读：末尾、无普通 Retrofit 参数处理器且类型为 Continuation 才会被当作挂起协议。业务形参漏写注解并不会自动变成 continuation。
if (result == null) {
  if (allowContinuation) {
    try {
      if (Utils.getRawType(parameterType) == Continuation.class) {
        isKotlinSuspendFunction = true;
        return null;
      }
    } catch (NoClassDefFoundError ignored) {
      // Ignored
    }
  }
  throw parameterError(method, p, "No Retrofit annotation found.");
```

带指定 callback executor 的普通 `Call<T>.enqueue`：网络返回 → 第 47 课解析 → 将交付 Runnable 排入 executor → 用户收到结果。把 executor 换成主线程不等于 JSON 也在主线程转。如果解析成功后、投递任务真正运行前取消，这个包装器仍可能转给用户一个取消失败。

换成 `suspend` 后，前文的跳过标记使默认适配不再依赖这套回调 executor；恢复地点主要由协程上下文决定。[对照实验](../labs/RetrofitLab.kt) 把普通回调送入一条手动放行的队列，确认转换计数先增加，再取消并放行，最终收到 `IOException("Canceled")`。不要用“代码写在界面类里”推断真实线程。

## 设计模式与取舍

这是回调到挂起的一次性 Adapter。与第 32 课手写桥接相比，Retrofit 还负责泛型模型、HTTP 分类和回调 executor 策略；不要再用一层冗余 suspendCoroutine 丢掉取消传播。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 结果解释与传输独立。 |
| OCP | 新增返回外壳走 CallAdapter。 |
| LSP | 普通值和 Response 的错误契约并不相同。 |
| ISP | 只需确认的端点明确使用 Unit。 |
| DIP | 测试注入受控客户端和调度上下文。 |
| LoD | UI 不应直接操纵原始网络线程。 |

## 易混点与验证

- **取消与撤销**：Call.cancel 是本地停止尝试，不回滚服务端已完成的写入。
- **错误码与 I/O**：只有拿到了 HTTP 才有状态码；转换异常也不能统一判为断网。
- **验证**：运行实验对同一 404、204 分别走三种签名。另把取消卡在本地拦截器入口，观察真实 Call 是否看到 isCanceled。

[闭卷练习 48](../exercises/48-retrofit-suspend.md) · ← [47 Retrofit 的 Converter、CallAdapter 与 OkHttpCall](47-retrofit-call.md) · [内容目录](../CONTENTS.md) · [49 Okio、DNS 与 TLS：首字节花在哪](49-okio.md) →
