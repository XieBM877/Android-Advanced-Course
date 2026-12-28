# 47 · Retrofit 的 Converter、CallAdapter 与 OkHttpCall

← [46 Retrofit 动态代理：接口如何变成可执行方法](46-retrofit.md) · [内容目录](../CONTENTS.md) · [48 Retrofit suspend：返回值、线程与取消](48-retrofit-suspend.md) →

> **本课目标**：追实参绑定、工厂选择、响应消费和错误分类。在仓库根目录运行 `python3 tools/study.py show 47` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

明明注册了 JSON Converter，服务端 404 的结构化错误却没有自动转成 User。先问两个问题：**外层要给业务什么调用形式，内层要把成功响应读成什么类型？**

> **源码范围**：Retrofit 3.0.0。

## 先走调用链

```text
解析期：HttpServiceMethod → CallAdapter.Factory → responseType → Converter.Factory
实参期：OkHttpCall.createRawCall → RequestFactory.create → ParameterHandler.apply → RequestBuilder 生成 Request
创建期：Request 返回 OkHttpCall → okhttp3.Call.Factory.newCall(request) → 本次底层 Call
响应期：OkHttpCall.parseResponse → 错误体缓冲、无正文成功、正常转换三路
```

```mermaid
sequenceDiagram
    participant A as 方法模型
    participant B as Adapter工厂
    participant C as Converter工厂
    participant D as Retrofit OkHttpCall
    participant E as RequestFactory
    participant F as OkHttp Call.Factory
    participant G as 底层 Call
    participant H as 业务方
    A->>B: Call 泛型外壳如何适配
    B-->>A: 内层类型 User
    A->>C: 找 ResponseBody 到 User 的转换
    D->>E: 绑定 Path 和 Query
    E-->>D: 返回构造完成的 Request
    D->>F: newCall(request)
    F-->>D: 返回底层 Call
    D->>G: execute 或 enqueue
    G-->>D: 原始 Response
    D->>D: parseResponse 区分状态与正文
    D-->>H: 交给上层回调或返回调用者
```

## 对着源码推演

### 按对象追，不要混同两个 Call

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:307-313`

```java
// 导读：适配器工厂按顺序询问，不能处理就返回 null。过宽的自定义工厂可能遮住后面更精确的实现。
int start = callAdapterFactories.indexOf(skipPast) + 1;
for (int i = start, count = callAdapterFactories.size(); i < count; i++) {
  CallAdapter<?, ?> adapter = callAdapterFactories.get(i).get(returnType, annotations, this);
  if (adapter != null) {
    return adapter;
  }
}
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/Retrofit.java:415-422`

```java
// 导读：响应 Converter 是另一组工厂。包装型工厂如果再次从自己开始找，可能递归，应该从自身之后委托。
int start = converterFactories.indexOf(skipPast) + 1;
for (int i = start, count = converterFactories.size(); i < count; i++) {
  Converter<ResponseBody, ?> converter =
      converterFactories.get(i).responseBodyConverter(type, annotations, this);
  if (converter != null) {
    //noinspection unchecked
    return (Converter<ResponseBody, T>) converter;
  }
```

Java `Call<List<User>>` 的外层由 CallAdapter 处理，`responseType()` 提供的是 `List<User>`，而不是把 `Call` 本身交给 JSON 库。请求体、字符串参数、响应体也有不同转换入口。选择转换器时看类型和注解，实际 conversion 才处理每次的字节。

**源码 · retrofit:3.0.0**　`rt!retrofit2/RequestFactory.java:123-132`

```java
// 导读：挂起函数最后一项是 continuation，并非服务端参数。其余实参按预解析的位置使用 handler。
if (isKotlinSuspendFunction) {
  // The Continuation is the last parameter and the handlers array contains null at that index.
  argumentCount--;
}

List<Object> argumentList = new ArrayList<>(argumentCount);
for (int p = 0; p < argumentCount; p++) {
  argumentList.add(args[p]);
  handlers[p].apply(requestBuilder, args[p]);
}
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/ParameterHandler.java:113-119`

```java
// 导读：Path 是路径的一部分，null 直接报参数错误。encoded 策略也影响最终 URL。
void apply(RequestBuilder builder, @Nullable T value) throws IOException {
  if (value == null) {
    throw Utils.parameterError(
        method, p, "Path parameter \"" + name + "\" value must not be null.");
  }
  builder.addPathParam(name, valueConverter.convert(value), encoded);
}
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/ParameterHandler.java:134-140`

```java
// 导读：Query 的 null 可以跳过。空串与缺失不一定有相同的服务端含义。
void apply(RequestBuilder builder, @Nullable T value) throws IOException {
  if (value == null) return; // Skip null values.

  String queryValue = valueConverter.convert(value);
  if (queryValue == null) return; // Skip converted but null values

  builder.addQueryParam(name, queryValue, encoded);
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/OkHttpCall.java:210-216`

```java
// 导读：Retrofit 的 OkHttpCall 只是包装；实际传输对象由 okhttp3.Call.Factory 用构造出的 Request 创建。
private okhttp3.Call createRawCall() throws IOException {
  okhttp3.Call call = callFactory.newCall(requestFactory.create(instance, args));
  if (call == null) {
    throw new NullPointerException("Call.Factory returned null.");
  }
  return call;
}
```

示例：baseUrl `https://example.invalid/api/` 加相对 `users/{id}` 得 `/api/users/7`；以 `/users/` 开始则从站点根解析。不要手拼字符串再二次编码。请求实参若是可变 DTO，延迟创建时可能观察到修改后的值，应定义快照时机。
### HTTP 已返回不等于成功正文存在

```mermaid
flowchart TD
    R{传输拿到 HTTP 响应吗} -->|否| IO[传输失败]
    R -->|是| S{状态为 2xx 吗}
    S -->|否| E[缓冲错误体并关闭原流]
    S -->|是| N{204 或 205 吗}
    N -->|是| V[成功响应但正文为空]
    N -->|否| T[调用成功正文 Converter]
    T -->|成功| U[成功响应带转换结果]
    T -->|失败| F[读取或解析失败]
    E --> A[返回给适配层]
    V --> A
    U --> A
```

沿图追一遍 `404` 和 `200 + 非法 JSON`。前者已经是一个结构完整的 HTTP 错误响应，后者则可能在成功正文的转换过程中失败。两条路的日志、重试策略和用户提示不应该完全相同。

**源码 · retrofit:3.0.0**　`rt!retrofit2/OkHttpCall.java:228-242`

```java
// 导读：非 2xx 缓冲错误体并关闭原流；204 和 205 直接以 null 成功，不走普通成功转换器。
int code = rawResponse.code();
if (code < 200 || code >= 300) {
  try {
    // Buffer the entire body to avoid future I/O.
    ResponseBody bufferedBody = Utils.buffer(rawBody);
    return Response.error(bufferedBody, rawResponse);
  } finally {
    rawBody.close();
  }
}

if (code == 204 || code == 205) {
  rawBody.close();
  return Response.success(null, rawResponse);
}
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/OkHttpCall.java:244-252`

```java
// 导读：解析器的 RuntimeException 可能掩盖已捕获的读取 IOException，包装体会先检查底层故障。
ExceptionCatchingResponseBody catchingBody = new ExceptionCatchingResponseBody(rawBody);
try {
  T body = responseConverter.convert(catchingBody);
  return Response.success(body, rawResponse);
} catch (RuntimeException e) {
  // If the underlying source threw an exception, propagate that rather than indicating it was
  // a runtime exception.
  catchingBody.throwIfCaught();
  throw e;
```

| 输入 | Java 或 Kotlin 普通 Call 的结果 | 业务动作 |
|---|---|---|
| 200 且数据合法 | 成功体 | 验证业务状态 |
| 200 但转换失败 | execute 抛错或 enqueue 失败回调 | 保留解析错误上下文，勿盲重试 |
| 204 或 205 | 成功但 body 为空 | 按协议显式处理 |
| 404 或 500 | 有 HTTP 响应、错误体另取 | 按单独错误模型解析，注意体积和隐私 |

非 2xx 缓冲会花内存，大错误页不能靠成功转换器的流式配置来解决。第 48 课再看为何同样一个 404 在 suspend 入口能抛成异常。

### 创建请求失败、转换失败和业务回调抛错发生在同一层吗？

**源码 · retrofit:3.0.0**　`rt!retrofit2/OkHttpCall.java:125-143`

```java
// 导读：首先认领这次执行，再获取或创建底层调用。此前已经记录的创建异常也能在没有发包时通过失败回调交付。
synchronized (this) {
  if (executed) throw new IllegalStateException("Already executed.");
  executed = true;

  call = rawCall;
  failure = creationFailure;
  if (call == null && failure == null) {
    try {
      call = rawCall = createRawCall();
    } catch (Throwable t) {
      throwIfFatal(t);
      failure = creationFailure = t;
    }
  }
}

if (failure != null) {
  callback.onFailure(this, failure);
  return;
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/OkHttpCall.java:153-168`

```java
// 导读：解析异常由 callFailure 交付；已经进入业务 onResponse 后抛出的非致命异常，在此包装层不会再回调一次失败。
public void onResponse(okhttp3.Call call, okhttp3.Response rawResponse) {
  Response<T> response;
  try {
    response = parseResponse(rawResponse);
  } catch (Throwable e) {
    throwIfFatal(e);
    callFailure(e);
    return;
  }

  try {
    callback.onResponse(OkHttpCall.this, response);
  } catch (Throwable t) {
    throwIfFatal(t);
    t.printStackTrace(); // TODO this is not great
  }
```

实际的调用方向是 `OkHttpCall.createRawCall` 先要求 `RequestFactory.create` 生成 Request，再把结果交给 **Call.Factory**。若必填 Path 参数为空，第一步就可能抛错，底层工厂不会拿到合法 Request。若服务已回 200 却给出无法转换的正文，底层调用已经完成了 HTTP 往返，失败落在 `parseResponse`。若 UI 回调自身抛错，再重试整次 HTTP 反而可能产生重复副作用。

还要区分是否经默认 executor 包装：在另一个 executor 稍后运行的用户代码，不在当前同步 try 块的调用栈里。故障日志至少标上“构建、传输、转换、回调执行”之一；`onFailure` 这个方法名本身不能证明断网。

## 设计模式与取舍

Adapter 改调用外壳，Converter 改数据表示；有序工厂链按能力挑选。把协议建模提前，便于重用，但须防止全能工厂截走专用处理器。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 把 HTTP 分类和领域错误映射分离。 |
| OCP | 扩展工厂要明确可接受类型。 |
| LSP | 自定义转换器遵守流读取与关闭契约。 |
| ISP | 错误模型与成功 DTO 分开。 |
| DIP | 传输依赖 Call.Factory，因此可以换受控端点。 |
| LoD | 页面不访问 rawCall 的内部缓存。 |

## 易混点与验证

- **Retrofit Call 与 OkHttp Call**：前者提供泛型协议，后者实际传输；两者都不是可以随便执行两遍的模板。
- **有响应与转换成功**：非 2xx 默认不是 Java enqueue 的网络失败，200 也可能解析失败。
- **验证**：在本地应用拦截器返回 200、204、404，比较 success Converter 调用次数与 body/errorBody，再使用 null Query 核对实际 URL。

[闭卷练习 47](../exercises/47-retrofit-call.md) · ← [46 Retrofit 动态代理：接口如何变成可执行方法](46-retrofit.md) · [内容目录](../CONTENTS.md) · [48 Retrofit suspend：返回值、线程与取消](48-retrofit-suspend.md) →
